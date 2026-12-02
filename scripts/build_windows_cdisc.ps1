param(
    [switch]$IncludeP21,
    [switch]$RecreateVenv
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepositoryRoot

$CdiscVendorRoot = Join-Path $RepositoryRoot "sidecars\cdisc-rules-checker\vendor"
$CoreRoot = Join-Path $CdiscVendorRoot "core"
$RulesPath = Join-Path $CoreRoot "resources\cache"
$RulesRevisionFile = Join-Path $CdiscVendorRoot "RULES_REVISION.txt"

if (-not (Test-Path (Join-Path $CoreRoot "core.py") -PathType Leaf)) {
    throw "Missing sidecars\cdisc-rules-checker\vendor\core\core.py. Add the approved CORE v1.0.0 tree to the project package."
}
if (-not (Test-Path $RulesPath)) {
    throw "Missing sidecars\cdisc-rules-checker\vendor\core\resources\cache rules directory."
}
if (-not (Test-Path $RulesRevisionFile -PathType Leaf)) {
    throw "Missing sidecars\cdisc-rules-checker\vendor\RULES_REVISION.txt. Add the approved rules revision on one line."
}
$RulesRevision = (Get-Content $RulesRevisionFile -Raw).Trim()
if (-not $RulesRevision) {
    throw "sidecars\cdisc-rules-checker\vendor\RULES_REVISION.txt must not be empty."
}

if ($RecreateVenv -and (Test-Path ".venv")) {
    Remove-Item -Recurse -Force ".venv"
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.12 -m venv .venv
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -c "import sys; assert sys.version_info[:2] == (3, 12), 'Python 3.12.x is required'"
        if ($LASTEXITCODE -ne 0) {
            throw "Python 3.12.x is required to build the CDISC package."
        }
        & python -m venv .venv
    }
    else {
        throw "Python 3.12.x was not found. Install it before building the CDISC package."
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Unable to create the Python 3.12 build environment."
    }
}

$BuildArguments = @{
    IncludeCdisc = $true
    CdiscManagedPip = $true
    CdiscCoreRoot = $CoreRoot
    CdiscRulesPath = $RulesPath
    CdiscRulesRevision = $RulesRevision
}
if ($IncludeP21) {
    $BuildArguments["IncludeP21"] = $true
}

$PreviousPipTrustedHost = $env:PIP_TRUSTED_HOST
$env:PIP_TRUSTED_HOST = "pypi.org files.pythonhosted.org"
try {
    & (Join-Path $PSScriptRoot "build_windows.ps1") @BuildArguments
}
finally {
    $env:PIP_TRUSTED_HOST = $PreviousPipTrustedHost
}
