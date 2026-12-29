param(
    [switch]$RecreateVenv,
    [switch]$IncludeValidationData
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepositoryRoot

# Build the two supported Viewer editions from the shared Standard/P21 pipeline.
$BuildArguments = @{ IncludeP21 = $true }
if ($RecreateVenv) {
    $BuildArguments["RecreateVenv"] = $true
}
& (Join-Path $PSScriptRoot "build_windows.ps1") @BuildArguments

$DistDirectory = (Resolve-Path "dist").Path
$VenvPython = (Resolve-Path ".venv\Scripts\python.exe").Path
$ResidueVerifier = (Resolve-Path "scripts\verify_windows_bundle.py").Path

$Archives = @(
    "SASDataViewer-Standard-Windows-x64.zip",
    "SASDataViewer-P21-Windows-x64.zip"
)
foreach ($ArchiveName in $Archives) {
    $Archive = Join-Path $DistDirectory $ArchiveName
    if (-not (Test-Path $Archive -PathType Leaf)) {
        throw "Expected release archive was not created: $ArchiveName"
    }
    & $VenvPython $ResidueVerifier $Archive
    $Info = Get-Item $Archive
    $Hash = Get-FileHash $Archive -Algorithm SHA256
    Write-Host "Release ZIP: $($Info.FullName)"
    Write-Host "ZIP size:    $([math]::Round($Info.Length / 1MB, 2)) MB"
    Write-Host "ZIP SHA256:  $($Hash.Hash)"
}

if ($IncludeValidationData) {
    $ValidationSource = Join-Path $RepositoryRoot "validation_data\etfl"
    if (-not (Test-Path $ValidationSource -PathType Container)) {
        throw "Missing validation_data\etfl. Add the pinned ETFL validation corpus before using -IncludeValidationData."
    }
    foreach ($RequiredName in @("adam", "metadata", "reference", "SOURCE.md", "LICENSE.siera")) {
        if (-not (Test-Path (Join-Path $ValidationSource $RequiredName))) {
            throw "ETFL validation corpus is missing required content: $RequiredName"
        }
    }

    $ValidationArchiveName = "SASDataViewer-ETFL-ValidationData.zip"
    $ValidationArchive = Join-Path $DistDirectory $ValidationArchiveName
    if (Test-Path $ValidationArchive) {
        Remove-Item -Force $ValidationArchive
    }
    Compress-Archive -Path (Join-Path $ValidationSource "*") `
        -DestinationPath $ValidationArchive -CompressionLevel Optimal
    $ValidationHash = (Get-FileHash $ValidationArchive -Algorithm SHA256).Hash.ToLowerInvariant()
    $ValidationChecksum = Join-Path $DistDirectory "$ValidationArchiveName.sha256"
    "$ValidationHash  $ValidationArchiveName" | Set-Content $ValidationChecksum -Encoding ascii
    Write-Host "ETFL validation ZIP: $ValidationArchive"
    Write-Host "ETFL ZIP SHA256:     $ValidationHash"
}

Write-Host "Viewer Windows packages are ready: Standard and P21-only."
