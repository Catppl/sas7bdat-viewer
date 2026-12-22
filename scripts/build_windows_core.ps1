param(
    [string]$PythonExe = "",
    [switch]$RecreateVenv
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$VenvDirectory = ".venv-core"

if ($RecreateVenv -and (Test-Path $VenvDirectory)) {
    Remove-Item -Recurse -Force $VenvDirectory
}
if (-not (Test-Path $VenvDirectory)) {
    if ($PythonExe) {
        $PythonCommand = $PythonExe
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $PythonCommand = "python"
    }
    elseif (Get-Command py -ErrorAction SilentlyContinue) {
        $PythonCommand = "py"
    }
    else {
        throw "Python 3.11 or newer was not found. Install 64-bit Python and try again."
    }
    & $PythonCommand -m venv $VenvDirectory
}

$VenvPython = (Resolve-Path "$VenvDirectory\Scripts\python.exe").Path
& $VenvPython -c "import platform, sys; assert sys.version_info >= (3, 11), 'Python 3.11 or newer is required'; assert platform.architecture()[0] == '64bit', '64-bit Python is required'; print('Build Python:', sys.executable); print('Version:', sys.version); print('Architecture:', platform.architecture()[0])"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements-build-core.txt
& "$VenvDirectory\Scripts\ruff.exe" check clinical_data_viewer tests run_core.py scripts\verify_windows_bundle.py
& "$VenvDirectory\Scripts\ruff.exe" format --check clinical_data_viewer tests run_core.py scripts\verify_windows_bundle.py
& $VenvPython -m compileall -q clinical_data_viewer tests run_core.py scripts\verify_windows_bundle.py
$PreviousQtPlatform = $env:QT_QPA_PLATFORM
$env:QT_QPA_PLATFORM = "offscreen"
try {
    & $VenvPython -m unittest tests.test_core_edition tests.test_sas_where_functions tests.test_regex_help_panel tests.test_sidecar_isolation
}
finally {
    $env:QT_QPA_PLATFORM = $PreviousQtPlatform
}

& "$VenvDirectory\Scripts\pyinstaller.exe" --noconfirm --clean SASDataViewerCore.spec
$BundleDirectory = (Resolve-Path "dist\SASDataViewer-Core").Path
$Executable = Resolve-Path "dist\SASDataViewer-Core\SASDataViewer.exe"
$Verifier = (Resolve-Path "scripts\verify_windows_bundle.py").Path
& $VenvPython $Verifier $BundleDirectory --edition core
$ArchivePath = Join-Path (Resolve-Path "dist").Path "SASDataViewer-Core-Windows-x64.zip"
if (Test-Path $ArchivePath) {
    Remove-Item -Force $ArchivePath
}
Compress-Archive -Path $BundleDirectory -DestinationPath $ArchivePath -CompressionLevel Optimal
& $VenvPython $Verifier $ArchivePath --edition core
$ArchiveInfo = Get-Item $ArchivePath
$ArchiveHash = Get-FileHash $ArchivePath -Algorithm SHA256
$ExecutableInfo = Get-Item $Executable
$ExecutableHash = Get-FileHash $Executable -Algorithm SHA256

Write-Host "Core build complete"
Write-Host "Bundle:     $BundleDirectory"
Write-Host "EXE:        $($ExecutableInfo.FullName)"
Write-Host "EXE size:   $([math]::Round($ExecutableInfo.Length / 1MB, 2)) MB"
Write-Host "EXE SHA256: $($ExecutableHash.Hash)"
Write-Host "ZIP:        $($ArchiveInfo.FullName)"
Write-Host "ZIP size:   $([math]::Round($ArchiveInfo.Length / 1MB, 2)) MB"
Write-Host "ZIP SHA256: $($ArchiveHash.Hash)"
