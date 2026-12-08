param(
    [string]$PythonExe = "",
    [switch]$RecreateVenv,
    [switch]$IncludeP21,
    [switch]$IncludeCdisc,
    [switch]$CdiscManagedPip,
    [string]$CdiscCoreRoot = "",
    [string]$CdiscCorePythonRuntime = "",
    [string]$CdiscRulesPath = "",
    [string]$CdiscRulesRevision = ""
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if ($RecreateVenv -and (Test-Path ".venv")) {
    Remove-Item -Recurse -Force ".venv"
}

if (-not (Test-Path ".venv")) {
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
    & $PythonCommand -m venv .venv
}

$VenvPython = (Resolve-Path ".venv\Scripts\python.exe").Path
& $VenvPython -c "import platform, sys; assert sys.version_info >= (3, 11), 'Python 3.11 or newer is required'; assert platform.architecture()[0] == '64bit', '64-bit Python is required'; print('Build Python:', sys.executable); print('Version:', sys.version); print('Architecture:', platform.architecture()[0])"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements-build.txt
& .\.venv\Scripts\ruff.exe check clinical_data_viewer tests run.py scripts\p21_bundle.py scripts\cdisc_rules_bundle.py
& .\.venv\Scripts\ruff.exe format --check clinical_data_viewer\integrations\p21 clinical_data_viewer\integrations\cdisc tests\test_p21_integration.py tests\test_p21_packaging.py tests\test_p21_excel_export.py tests\test_cdisc_integration.py tests\test_cdisc_packaging.py run.py scripts\p21_bundle.py scripts\cdisc_rules_bundle.py
& $VenvPython -m compileall -q clinical_data_viewer tests run.py scripts\p21_bundle.py scripts\cdisc_rules_bundle.py
$PreviousQtPlatform = $env:QT_QPA_PLATFORM
$env:QT_QPA_PLATFORM = "offscreen"
try {
    & $VenvPython -m unittest discover -s tests -v
}
finally {
    $env:QT_QPA_PLATFORM = $PreviousQtPlatform
}
& .\.venv\Scripts\pyinstaller.exe --noconfirm --clean SASDataViewer.spec

$BundleDirectory = (Resolve-Path "dist\SASDataViewer").Path
$Executable = Resolve-Path "dist\SASDataViewer\SASDataViewer.exe"
$BundleVerifier = (Resolve-Path "scripts\p21_bundle.py").Path
$ResidueVerifier = (Resolve-Path "scripts\verify_windows_bundle.py").Path
& $VenvPython $BundleVerifier verify --viewer-bundle $BundleDirectory --edition base
& $VenvPython $ResidueVerifier $BundleDirectory
$ExecutableInfo = Get-Item $Executable
$ExecutableHash = Get-FileHash $Executable -Algorithm SHA256
$ArchivePath = Join-Path (Resolve-Path "dist").Path "SASDataViewer-Windows-x64.zip"
if (Test-Path $ArchivePath) {
    Remove-Item -Force $ArchivePath
}
Compress-Archive -Path $BundleDirectory -DestinationPath $ArchivePath -CompressionLevel Optimal
$ArchiveInfo = Get-Item $ArchivePath
$ArchiveHash = Get-FileHash $ArchivePath -Algorithm SHA256

Write-Host "Base build complete"
Write-Host "Bundle:     $BundleDirectory"
Write-Host "EXE:        $($ExecutableInfo.FullName)"
Write-Host "EXE size:   $([math]::Round($ExecutableInfo.Length / 1MB, 2)) MB"
Write-Host "EXE SHA256: $($ExecutableHash.Hash)"
Write-Host "ZIP:        $($ArchiveInfo.FullName)"
Write-Host "ZIP size:   $([math]::Round($ArchiveInfo.Length / 1MB, 2)) MB"
Write-Host "ZIP SHA256: $($ArchiveHash.Hash)"

if ($IncludeP21) {
    & $VenvPython -m pip install .\sidecars\p21-issue-explorer
    & .\.venv\Scripts\ruff.exe check sidecars\p21-issue-explorer\src sidecars\p21-issue-explorer\tests sidecars\p21-issue-explorer\run_p21.py
    & .\.venv\Scripts\ruff.exe format --check sidecars\p21-issue-explorer\src sidecars\p21-issue-explorer\tests sidecars\p21-issue-explorer\run_p21.py
    & $VenvPython -m compileall -q sidecars\p21-issue-explorer\src sidecars\p21-issue-explorer\tests sidecars\p21-issue-explorer\run_p21.py

    $PreviousPythonPath = $env:PYTHONPATH
    $PreviousSidecarQtPlatform = $env:QT_QPA_PLATFORM
    $env:PYTHONPATH = (Resolve-Path "sidecars\p21-issue-explorer\src").Path
    $env:QT_QPA_PLATFORM = "offscreen"
    try {
        & $VenvPython -m unittest discover -s sidecars\p21-issue-explorer\tests -v
    }
    finally {
        $env:PYTHONPATH = $PreviousPythonPath
        $env:QT_QPA_PLATFORM = $PreviousSidecarQtPlatform
    }

    & .\.venv\Scripts\pyinstaller.exe --noconfirm --clean sidecars\p21-issue-explorer\P21IssueExplorer.spec
    $SidecarBundle = (Resolve-Path "dist\P21IssueExplorer").Path
    $SidecarExecutable = (Resolve-Path "dist\P21IssueExplorer\P21IssueExplorer.exe").Path
    $SidecarSmoke = Start-Process -FilePath $SidecarExecutable -ArgumentList "--smoke-test" -Wait -PassThru
    if ($SidecarSmoke.ExitCode -ne 0) {
        throw "P21 side-car packaged smoke test failed with exit code $($SidecarSmoke.ExitCode)."
    }
    & $VenvPython $BundleVerifier stage --viewer-bundle $BundleDirectory --sidecar-bundle $SidecarBundle
    & $VenvPython $BundleVerifier verify --viewer-bundle $BundleDirectory --edition p21
    & $VenvPython $ResidueVerifier $BundleDirectory

    $P21ArchivePath = Join-Path (Resolve-Path "dist").Path "SASDataViewer-P21-Windows-x64.zip"
    if (Test-Path $P21ArchivePath) {
        Remove-Item -Force $P21ArchivePath
    }
    Compress-Archive -Path $BundleDirectory -DestinationPath $P21ArchivePath -CompressionLevel Optimal
    $P21ArchiveInfo = Get-Item $P21ArchivePath
    $P21ArchiveHash = Get-FileHash $P21ArchivePath -Algorithm SHA256
    $P21Executable = Resolve-Path "dist\SASDataViewer\_internal\p21-sidecar\P21IssueExplorer.exe"
    $P21ExecutableHash = Get-FileHash $P21Executable -Algorithm SHA256

    Write-Host "P21 build complete"
    Write-Host "Side-car:        $P21Executable"
    Write-Host "Side-car SHA256: $($P21ExecutableHash.Hash)"
    Write-Host "ZIP:             $($P21ArchiveInfo.FullName)"
    Write-Host "ZIP size:        $([math]::Round($P21ArchiveInfo.Length / 1MB, 2)) MB"
    Write-Host "ZIP SHA256:      $($P21ArchiveHash.Hash)"
}

if ($IncludeCdisc) {
    if (-not $CdiscCoreRoot -or -not $CdiscRulesPath -or -not $CdiscRulesRevision) {
        throw "-IncludeCdisc requires -CdiscCoreRoot, -CdiscRulesPath, and -CdiscRulesRevision."
    }
    if (-not $CdiscManagedPip -and -not $CdiscCorePythonRuntime) {
        throw "Portable mode requires -CdiscCorePythonRuntime. Use -CdiscManagedPip for first-run installation instead."
    }
    & $VenvPython -c "import sys; assert sys.version_info[:2] == (3, 12), 'CDISC side-car build requires Python 3.12.x'"
    & $VenvPython -m pip install .\sidecars\cdisc-rules-checker
    & .\.venv\Scripts\ruff.exe check sidecars\cdisc-rules-checker\src sidecars\cdisc-rules-checker\tests sidecars\cdisc-rules-checker\run_cdisc.py
    & .\.venv\Scripts\ruff.exe format --check sidecars\cdisc-rules-checker\src sidecars\cdisc-rules-checker\tests sidecars\cdisc-rules-checker\run_cdisc.py
    & $VenvPython -m compileall -q sidecars\cdisc-rules-checker\src sidecars\cdisc-rules-checker\tests sidecars\cdisc-rules-checker\run_cdisc.py

    $PreviousPythonPath = $env:PYTHONPATH
    $PreviousSidecarQtPlatform = $env:QT_QPA_PLATFORM
    $env:PYTHONPATH = (Resolve-Path "sidecars\cdisc-rules-checker\src").Path
    $env:QT_QPA_PLATFORM = "offscreen"
    try {
        & $VenvPython -m unittest discover -s sidecars\cdisc-rules-checker\tests -v
    }
    finally {
        $env:PYTHONPATH = $PreviousPythonPath
        $env:QT_QPA_PLATFORM = $PreviousSidecarQtPlatform
    }

    & .\.venv\Scripts\pyinstaller.exe --noconfirm --clean sidecars\cdisc-rules-checker\CdiscRulesChecker.spec
    $CdiscSidecarBundle = (Resolve-Path "dist\CdiscRulesChecker").Path
    $CdiscSidecarExecutable = (Resolve-Path "dist\CdiscRulesChecker\CdiscRulesChecker.exe").Path
    $CdiscSmoke = Start-Process -FilePath $CdiscSidecarExecutable -ArgumentList "--smoke-test" -Wait -PassThru
    if ($CdiscSmoke.ExitCode -ne 0) {
        throw "CDISC side-car packaged smoke test failed with exit code $($CdiscSmoke.ExitCode)."
    }
    $ResolvedCdiscCoreRoot = (Resolve-Path $CdiscCoreRoot).Path
    $ResolvedCdiscRulesPath = (Resolve-Path $CdiscRulesPath).Path
    $CdiscStageArguments = @(
        "stage",
        "--viewer-bundle", $BundleDirectory,
        "--sidecar-bundle", $CdiscSidecarBundle,
        "--core-root", $ResolvedCdiscCoreRoot,
        "--rules-path", $ResolvedCdiscRulesPath,
        "--rules-revision", $CdiscRulesRevision
    )
    if ($CdiscManagedPip) {
        $CdiscStageArguments += @("--runtime-mode", "managed-pip")
    }
    else {
        $ResolvedCdiscCorePythonRuntime = (Resolve-Path $CdiscCorePythonRuntime).Path
        $CdiscStageArguments += @("--core-python-runtime", $ResolvedCdiscCorePythonRuntime)
    }
    & $VenvPython $CdiscBundleVerifier @CdiscStageArguments
    & $VenvPython $CdiscBundleVerifier verify --viewer-bundle $BundleDirectory --edition cdisc
    if ($IncludeP21) {
        & $VenvPython $BundleVerifier verify --viewer-bundle $BundleDirectory --edition p21
        $CdiscArchiveName = "SASDataViewer-P21-CDISC-Windows-x64.zip"
    }
    else {
        & $VenvPython $BundleVerifier verify --viewer-bundle $BundleDirectory --edition base
        $CdiscArchiveName = "SASDataViewer-CDISC-Windows-x64.zip"
    }

    $CdiscManifestPath = Resolve-Path "dist\SASDataViewer\_internal\cdisc-rules-checker-manifest.json"
    $CdiscManifest = Get-Content $CdiscManifestPath -Raw | ConvertFrom-Json
    $PackagedCdiscExecutable = Join-Path (Split-Path $CdiscManifestPath) $CdiscManifest.executable
    if (-not $CdiscManagedPip) {
        $ProbeArguments = @($CdiscManifest.arguments) + @("--probe-json")
        $ProbeJson = & $PackagedCdiscExecutable $ProbeArguments
        if ($LASTEXITCODE -ne 0) {
            throw "Packaged CDISC CORE probe failed with exit code $LASTEXITCODE."
        }
        $Probe = $ProbeJson | ConvertFrom-Json
        if (-not $Probe.validation_available -or $Probe.engine.engine_version -ne "1.0.0") {
            throw "Packaged CDISC CORE probe did not confirm Engine v1.0.0."
        }
    }
    else {
        Write-Host "Managed-pip mode: the first target-machine launch installs dependencies and runs the CORE probe."
    }

    $CdiscArchivePath = Join-Path (Resolve-Path "dist").Path $CdiscArchiveName
    if (Test-Path $CdiscArchivePath) {
        Remove-Item -Force $CdiscArchivePath
    }
    Compress-Archive -Path $BundleDirectory -DestinationPath $CdiscArchivePath -CompressionLevel Optimal
    $CdiscArchiveInfo = Get-Item $CdiscArchivePath
    $CdiscArchiveHash = Get-FileHash $CdiscArchivePath -Algorithm SHA256
    $CdiscExecutableHash = Get-FileHash $PackagedCdiscExecutable -Algorithm SHA256

    Write-Host "CDISC build complete"
    Write-Host "Side-car:        $PackagedCdiscExecutable"
    Write-Host "Side-car SHA256: $($CdiscExecutableHash.Hash)"
    Write-Host "Rules revision:  $CdiscRulesRevision"
    Write-Host "Rules SHA256:    $($CdiscManifest.rules_sha256)"
    Write-Host "ZIP:             $($CdiscArchiveInfo.FullName)"
    Write-Host "ZIP size:        $([math]::Round($CdiscArchiveInfo.Length / 1MB, 2)) MB"
    Write-Host "ZIP SHA256:      $($CdiscArchiveHash.Hash)"
}
