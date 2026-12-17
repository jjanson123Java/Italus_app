[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TargetRoot,

    [Parameter(Mandatory = $true)]
    [string]$OutputRoot,

    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,

    [switch]$ManifestOnly
)

$ErrorActionPreference = "Stop"

function Resolve-ExistingDirectory([string]$PathValue) {
    $resolved = (Resolve-Path -LiteralPath $PathValue -ErrorAction Stop).Path
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
        throw "Expected a directory: $resolved"
    }
    return $resolved.TrimEnd('\')
}

function Relative-Path([string]$Root, [string]$PathValue) {
    $rootUri = [Uri]($Root.TrimEnd('\') + '\')
    $pathUri = [Uri]$PathValue
    return [Uri]::UnescapeDataString($rootUri.MakeRelativeUri($pathUri).ToString()).Replace('/', '\')
}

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

function File-Record([string]$Root, [string]$PathValue) {
    $item = Get-Item -LiteralPath $PathValue -Force
    return [ordered]@{
        relative_path = Relative-Path $Root $item.FullName
        bytes = [int64]$item.Length
        sha256 = File-Sha256 $item.FullName
    }
}

function Command-Output([string]$CommandName, [string[]]$Arguments) {
    try {
        $command = Get-Command $CommandName -ErrorAction Stop
        return ((& $command.Source @Arguments 2>&1) | Out-String).Trim()
    }
    catch {
        return "unavailable: $($_.Exception.Message)"
    }
}

$root = Resolve-ExistingDirectory $TargetRoot
$requiredMarkers = @(
    (Join-Path $root 'app\services'),
    (Join-Path $root 'frontend\workspace.js'),
    (Join-Path $root 'run_dev.ps1')
)
if ($requiredMarkers | Where-Object { -not (Test-Path -LiteralPath $_) }) {
    throw "Italus workspace markers were not found under: $root"
}

$sourceRoots = @('app', 'frontend', 'scripts', 'tests', 'docs', 'tools', 'architecture', 'assets', 'canon_packs', 'canon_sources', 'canon_manifests')
$projectDataRoots = @('data/projects')
$excludedRoots = @('.git', '.venv', '.test_runs', '.pytest_cache', '.test-artifacts', 'tmp', 'output', 'data/models')
$rootFiles = @('.gitignore', 'run_dev.ps1', 'requirements.txt', 'pyproject.toml', 'pytest.ini')

$gitHead = (& git -C $root rev-parse HEAD 2>$null | Select-Object -First 1)
$gitBranch = (& git -C $root branch --show-current 2>$null | Select-Object -First 1)
$gitStatus = @(& git -C $root status --short 2>$null)
$gitRefs = @(& git -C $root show-ref 2>$null)

$pythonPath = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $pythonPath = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
}
$pythonVersion = if ($pythonPath) { ((& $pythonPath --version 2>&1) | Out-String).Trim() } else { 'unavailable' }
$pipFreeze = if ($pythonPath) { @(& $pythonPath -m pip freeze 2>$null) } else { @() }

$modelRecords = @()
$productionModelRoot = Join-Path $root 'data\models\nli-deberta-v3-xsmall-onnx'
if (Test-Path -LiteralPath $productionModelRoot) {
    $modelRecords = @(
        Get-ChildItem -LiteralPath $productionModelRoot -Force -File -Recurse |
            Sort-Object FullName |
            ForEach-Object { File-Record $root $_.FullName }
    )
}

$manifestParent = Split-Path -Parent $ManifestPath
if ($manifestParent) {
    New-Item -ItemType Directory -Path $manifestParent -Force | Out-Null
}
$output = [IO.Path]::GetFullPath($OutputRoot)

$artifacts = [ordered]@{
    source_archive = $null
    project_data_archive = $null
    git_bundle = $null
}

if (-not $ManifestOnly) {
    New-Item -ItemType Directory -Path $output -Force | Out-Null
    $sourceArchive = Join-Path $output 'italus-current-source.zip'
    $projectArchive = Join-Path $output 'italus-current-project-data.zip'
    $gitBundle = Join-Path $output 'italus-branches-and-tags.bundle'

    $sourcePaths = @()
    foreach ($relative in $sourceRoots) {
        $candidate = Join-Path $root $relative
        if (Test-Path -LiteralPath $candidate) { $sourcePaths += $candidate }
    }
    foreach ($relative in $rootFiles) {
        $candidate = Join-Path $root $relative
        if (Test-Path -LiteralPath $candidate) { $sourcePaths += $candidate }
    }
    Compress-Archive -LiteralPath $sourcePaths -DestinationPath $sourceArchive -CompressionLevel Optimal -Force

    $projectPaths = @()
    foreach ($relative in $projectDataRoots) {
        $candidate = Join-Path $root $relative
        if (Test-Path -LiteralPath $candidate) { $projectPaths += $candidate }
    }
    $voiceStore = Join-Path $root 'data\author_voice.sqlite3'
    if (Test-Path -LiteralPath $voiceStore) { $projectPaths += $voiceStore }
    if ($projectPaths.Count -gt 0) {
        Compress-Archive -LiteralPath $projectPaths -DestinationPath $projectArchive -CompressionLevel Optimal -Force
    }

    & git -C $root bundle create $gitBundle --branches --tags
    if ($LASTEXITCODE -ne 0) { throw "Git bundle creation failed with exit code $LASTEXITCODE" }
    & git -C $root bundle verify $gitBundle | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Git bundle verification failed with exit code $LASTEXITCODE" }

    $artifacts.source_archive = File-Record $output $sourceArchive
    if (Test-Path -LiteralPath $projectArchive) { $artifacts.project_data_archive = File-Record $output $projectArchive }
    $artifacts.git_bundle = File-Record $output $gitBundle
}

$manifest = [ordered]@{
    schema_version = 'italus.chapter-planning-baseline.v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    target_root = $root
    output_root = $output
    manifest_only = [bool]$ManifestOnly
    source_roots = $sourceRoots
    project_data_roots = $projectDataRoots
    excluded_roots = $excludedRoots
    git = [ordered]@{
        head = [string]$gitHead
        branch = [string]$gitBranch
        status = $gitStatus
        refs = $gitRefs
    }
    environment = [ordered]@{
        os = [Environment]::OSVersion.VersionString
        powershell = $PSVersionTable.PSVersion.ToString()
        python = $pythonVersion
        pip_freeze = $pipFreeze
        ollama_version = Command-Output 'ollama.exe' @('--version')
        ollama_models = Command-Output 'ollama.exe' @('list')
    }
    production_model_files = $modelRecords
    artifacts = $artifacts
}

$manifest | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $ManifestPath -Encoding UTF8
Write-Output "BASELINE_MANIFEST=$([IO.Path]::GetFullPath($ManifestPath))"
if (-not $ManifestOnly) {
    Write-Output "BASELINE_OUTPUT=$output"
    Write-Output "BASELINE_CAPTURED"
}

