param(
    [switch]$RecreateVenv,
    [switch]$IncludeValidationData
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepositoryRoot

# Reuse the approved CDISC wrapper so the all-editions build keeps the same
# Python 3.12, CORE, rules, trusted-host and full validation contract.
$BuildArguments = @{ IncludeP21 = $true }
if ($RecreateVenv) {
    $BuildArguments["RecreateVenv"] = $true
}
if ($IncludeValidationData) {
    $BuildArguments["IncludeValidationData"] = $true
}
& (Join-Path $PSScriptRoot "build_windows_cdisc.ps1") @BuildArguments

# build_windows_cdisc.ps1 -IncludeP21 leaves the final onedir bundle in the
# combined P21+CDISC state.  Derive CDISC-only from that verified bundle rather
# than rebuilding the Viewer and rerunning the complete test/build pipeline.
$BundleDirectory = (Resolve-Path "dist\SASDataViewer").Path
$VenvPython = (Resolve-Path ".venv\Scripts\python.exe").Path
$P21BundleVerifier = (Resolve-Path "scripts\p21_bundle.py").Path
$CdiscBundleVerifier = (Resolve-Path "scripts\cdisc_rules_bundle.py").Path
$ResidueVerifier = (Resolve-Path "scripts\verify_windows_bundle.py").Path
$ScratchRoot = Join-Path ([System.IO.Path]::GetTempPath()) (
    "sasdataviewer-cdisc-only-" + [Guid]::NewGuid().ToString("N")
)
$CdiscOnlyBundle = Join-Path $ScratchRoot "SASDataViewer"
$CdiscArchivePath = Join-Path (Resolve-Path "dist").Path "SASDataViewer-CDISC-Windows-x64.zip"

try {
    New-Item -ItemType Directory -Path $ScratchRoot -Force | Out-Null
    Copy-Item -Path $BundleDirectory -Destination $ScratchRoot -Recurse

    $P21Manifest = Join-Path $CdiscOnlyBundle "_internal\p21-sidecar-manifest.json"
    $P21Directory = Join-Path $CdiscOnlyBundle "_internal\p21-sidecar"
    if (Test-Path $P21Manifest) {
        Remove-Item -Force $P21Manifest
    }
    if (Test-Path $P21Directory) {
        Remove-Item -Recurse -Force $P21Directory
    }

    & $VenvPython $P21BundleVerifier verify `
        --viewer-bundle $CdiscOnlyBundle --edition base
    & $VenvPython $CdiscBundleVerifier verify `
        --viewer-bundle $CdiscOnlyBundle --edition cdisc

    if (Test-Path $CdiscArchivePath) {
        Remove-Item -Force $CdiscArchivePath
    }
    Compress-Archive -Path $CdiscOnlyBundle `
        -DestinationPath $CdiscArchivePath -CompressionLevel Optimal
}
finally {
    if (Test-Path $ScratchRoot) {
        Remove-Item -Recurse -Force $ScratchRoot
    }
}

if ($IncludeValidationData) {
    $ValidationSource = Join-Path $RepositoryRoot "validation_data\etfl"
    if (-not (Test-Path $ValidationSource -PathType Container)) {
        throw "Missing validation_data\etfl. Add the pinned ETFL validation corpus before using -IncludeValidationData."
    }
    $ValidationDestination = Join-Path $BundleDirectory "validation_data\etfl"
    if (Test-Path $ValidationDestination) {
        Remove-Item -Recurse -Force $ValidationDestination
    }
    New-Item -ItemType Directory -Path (Split-Path $ValidationDestination) -Force | Out-Null
    Copy-Item -Path $ValidationSource -Destination $ValidationDestination -Recurse

    & $VenvPython $P21BundleVerifier verify `
        --viewer-bundle $BundleDirectory --edition p21
    & $VenvPython $CdiscBundleVerifier verify `
        --viewer-bundle $BundleDirectory --edition cdisc

    $CombinedArchivePath = Join-Path (Resolve-Path "dist").Path "SASDataViewer-P21-CDISC-Windows-x64.zip"
    if (Test-Path $CombinedArchivePath) {
        Remove-Item -Force $CombinedArchivePath
    }
    Compress-Archive -Path $BundleDirectory `
        -DestinationPath $CombinedArchivePath -CompressionLevel Optimal
    Write-Host "ETFL validation data included only in $CombinedArchivePath"
}

$Archives = @(
    "SASDataViewer-Windows-x64.zip",
    "SASDataViewer-P21-Windows-x64.zip",
    "SASDataViewer-CDISC-Windows-x64.zip",
    "SASDataViewer-P21-CDISC-Windows-x64.zip"
)
foreach ($ArchiveName in $Archives) {
    $Archive = Join-Path (Resolve-Path "dist").Path $ArchiveName
    if (-not (Test-Path $Archive -PathType Leaf)) {
        throw "Expected release archive was not created: $ArchiveName"
    }
    if ($ArchiveName -in @(
            "SASDataViewer-Windows-x64.zip",
            "SASDataViewer-P21-Windows-x64.zip"
        )) {
        & $VenvPython $ResidueVerifier $Archive
    }
    $Info = Get-Item $Archive
    $Hash = Get-FileHash $Archive -Algorithm SHA256
    Write-Host "Release ZIP: $($Info.FullName)"
    Write-Host "ZIP size:    $([math]::Round($Info.Length / 1MB, 2)) MB"
    Write-Host "ZIP SHA256:  $($Hash.Hash)"
}

Write-Host "All four Windows release packages are ready."
