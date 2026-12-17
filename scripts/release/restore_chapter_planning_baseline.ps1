[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SnapshotRoot,

    [Parameter(Mandatory = $true)]
    [string]$DestinationRoot,

    [int]$BackendPort = 18010,

    [string]$PythonPath,

    [switch]$SkipGit,

    [switch]$SkipSmoke
)

$ErrorActionPreference = "Stop"

function File-Sha256([string]$PathValue) {
    $stream = [IO.File]::OpenRead($PathValue)
    try {
        $algorithm = [Security.Cryptography.SHA256]::Create()
        try {
            return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '').ToLowerInvariant()
        }
        finally { $algorithm.Dispose() }
    }
    finally { $stream.Dispose() }
}

function Resolve-Artifact([string]$Root, $Record, [string]$Label) {
    if ($null -eq $Record) { return $null }
    $relative = [string]$Record.relative_path
    if ([string]::IsNullOrWhiteSpace($relative)) { throw "$Label has no relative_path" }
    $candidate = [IO.Path]::GetFullPath((Join-Path $Root $relative))
    $prefix = $Root.TrimEnd('\') + '\'
    if (-not $candidate.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label resolves outside the snapshot root: $candidate"
    }
    if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { throw "$Label is missing: $candidate" }
    $actual = File-Sha256 $candidate
    if ($actual -ne ([string]$Record.sha256).ToLowerInvariant()) {
        throw "$Label SHA-256 mismatch: $candidate"
    }
    return $candidate
}

function Expand-ZipOverwrite([string]$ArchivePath, [string]$DestinationPath) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    New-Item -ItemType Directory -Path $DestinationPath -Force | Out-Null
    $destinationFull = [IO.Path]::GetFullPath($DestinationPath).TrimEnd('\')
    $prefix = $destinationFull + '\'
    $archive = [IO.Compression.ZipFile]::OpenRead($ArchivePath)
    try {
        foreach ($entry in $archive.Entries) {
            $entryPath = $entry.FullName.Replace('/', '\')
            $target = [IO.Path]::GetFullPath((Join-Path $destinationFull $entryPath))
            if (-not $target.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Archive entry resolves outside destination: $($entry.FullName)"
            }
            if ([string]::IsNullOrEmpty($entry.Name)) {
                New-Item -ItemType Directory -Path $target -Force | Out-Null
                continue
            }
            $parent = Split-Path -Parent $target
            if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
            $input = $entry.Open()
            $output = [IO.File]::Open($target, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
            try { $input.CopyTo($output) }
            finally { $output.Dispose(); $input.Dispose() }
        }
    }
    finally { $archive.Dispose() }
}

$snapshot = (Resolve-Path -LiteralPath $SnapshotRoot -ErrorAction Stop).Path.TrimEnd('\')
$manifestPath = Join-Path $snapshot 'manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw "Baseline manifest is missing: $manifestPath" }
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ([string]$manifest.schema_version -ne 'italus.chapter-planning-baseline.v1') {
    throw "Unsupported baseline manifest schema: $($manifest.schema_version)"
}

$destination = [IO.Path]::GetFullPath($DestinationRoot).TrimEnd('\')
$driveRoot = [IO.Path]::GetPathRoot($destination).TrimEnd('\')
if ($destination.Equals($driveRoot, [StringComparison]::OrdinalIgnoreCase)) { throw "Refusing to restore into a drive root" }
if ($manifest.target_root -and $destination.Equals([IO.Path]::GetFullPath([string]$manifest.target_root).TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to restore over the captured working installation"
}
if (Test-Path -LiteralPath $destination) {
    if (@(Get-ChildItem -LiteralPath $destination -Force).Count -gt 0) { throw "Restore destination is not empty: $destination" }
} else {
    New-Item -ItemType Directory -Path $destination -Force | Out-Null
}

$sourceArchive = Resolve-Artifact $snapshot $manifest.artifacts.source_archive 'source archive'
$projectArchive = Resolve-Artifact $snapshot $manifest.artifacts.project_data_archive 'project data archive'
$gitBundle = Resolve-Artifact $snapshot $manifest.artifacts.git_bundle 'Git bundle'

if (-not $SkipGit -and $gitBundle) {
    if (@(Get-ChildItem -LiteralPath $destination -Force).Count -gt 0) { throw "Git restore requires an empty destination" }
    Remove-Item -LiteralPath $destination -Force
    $capturedBranch = [string]$manifest.git.branch
    if ([string]::IsNullOrWhiteSpace($capturedBranch)) {
        & git -c core.longpaths=true clone $gitBundle $destination
    } else {
        & git -c core.longpaths=true clone --branch $capturedBranch $gitBundle $destination
    }
    if ($LASTEXITCODE -ne 0) { throw "Git clone from baseline bundle failed with exit code $LASTEXITCODE" }
    & git -C $destination config core.longpaths true
    if ($LASTEXITCODE -ne 0) { throw "Could not enable long-path support in restored repository" }
}

Expand-ZipOverwrite $sourceArchive $destination
if ($projectArchive) {
    $dataRoot = Join-Path $destination 'data'
    New-Item -ItemType Directory -Path $dataRoot -Force | Out-Null
    Expand-ZipOverwrite $projectArchive $dataRoot
}

$markers = @(
    (Join-Path $destination 'app\services'),
    (Join-Path $destination 'frontend\workspace.js'),
    (Join-Path $destination 'run_dev.ps1'),
    (Join-Path $destination 'data\projects')
)
$missing = @($markers | Where-Object { -not (Test-Path -LiteralPath $_) })
if ($missing.Count -gt 0) { throw "Restored workspace markers are missing: $($missing -join ', ')" }

$smoke = [ordered]@{ skipped = [bool]$SkipSmoke; passed = $false; url = $null; error = $null }
if (-not $SkipSmoke) {
    if (-not $PythonPath) {
        if ($manifest.target_root) { $PythonPath = Join-Path ([string]$manifest.target_root) '.venv\Scripts\python.exe' }
    }
    if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "A working PythonPath is required for restore smoke testing"
    }
    $listener = Get-NetTCPConnection -LocalPort $BackendPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { throw "Restore smoke-test port $BackendPort is already in use" }
    $arguments = @('-m', 'uvicorn', 'app.api.main:app', '--host', '127.0.0.1', '--port', [string]$BackendPort)
    $process = Start-Process -FilePath $PythonPath -ArgumentList $arguments -WorkingDirectory $destination -WindowStyle Hidden -PassThru
    try {
        $url = "http://127.0.0.1:$BackendPort/"
        $deadline = (Get-Date).AddSeconds(45)
        $response = $null
        do {
            Start-Sleep -Milliseconds 500
            try { $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3 } catch { $response = $null }
        } while ($null -eq $response -and -not $process.HasExited -and (Get-Date) -lt $deadline)
        if ($null -eq $response) { throw "Restored Italus did not answer $url within 45 seconds" }
        if ([int]$response.StatusCode -ne 200) { throw "Restored Italus returned HTTP $($response.StatusCode)" }
        $smoke.skipped = $false
        $smoke.passed = $true
        $smoke.url = $url
    }
    catch {
        $smoke.error = $_.Exception.Message
        throw
    }
    finally {
        if ($process -and -not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
    }
}

$evidence = [ordered]@{
    schema_version = 'italus.chapter-planning-baseline-restore.v1'
    verified_utc = [DateTime]::UtcNow.ToString('o')
    snapshot_root = $snapshot
    destination_root = $destination
    source_sha256_verified = $true
    project_data_sha256_verified = [bool]$projectArchive
    git_bundle_sha256_verified = [bool]$gitBundle
    smoke = $smoke
}
$evidencePath = Join-Path $snapshot 'restore-evidence.json'
$evidence | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $evidencePath -Encoding UTF8

Write-Output "RESTORE_EVIDENCE=$evidencePath"
Write-Output 'BASELINE_RESTORE_VERIFIED'

