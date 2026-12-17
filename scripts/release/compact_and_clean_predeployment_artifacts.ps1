[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TargetRoot,

    [ValidateSet('DryRun', 'Apply')]
    [string]$Mode = 'DryRun',

    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,

    [string]$EvidenceIndexPath,

    [switch]$IncludeRollbackBackups
)

$ErrorActionPreference = "Stop"

function Resolve-ExistingDirectory([string]$PathValue) {
    $resolved = (Resolve-Path -LiteralPath $PathValue -ErrorAction Stop).Path
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
        throw "Expected a directory: $resolved"
    }
    return $resolved.TrimEnd('\')
}

function Directory-Size([string]$PathValue) {
    if (-not (Test-Path -LiteralPath $PathValue)) { return [int64]0 }
    $item = Get-Item -LiteralPath $PathValue -Force
    if (-not $item.PSIsContainer) { return [int64]$item.Length }
    $sum = (Get-ChildItem -LiteralPath $PathValue -Force -File -Recurse -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    if ($null -eq $sum) { return [int64]0 }
    return [int64]$sum
}

function Is-WithinRoot([string]$Root, [string]$Candidate) {
    $rootPrefix = $Root.TrimEnd('\') + '\'
    return $Candidate.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase) -and
        -not $Candidate.Equals($Root, [StringComparison]::OrdinalIgnoreCase)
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

function Write-TestRunEvidence([string]$Root, [string]$Destination) {
    $testRoot = Join-Path $Root '.test_runs'
    if (-not (Test-Path -LiteralPath $testRoot)) { return }
    $records = @()
    Get-ChildItem -LiteralPath $testRoot -Force -Directory | Sort-Object Name | ForEach-Object {
        $run = $_
        $files = @(Get-ChildItem -LiteralPath $run.FullName -Force -File -Recurse -ErrorAction SilentlyContinue)
        $reportRecords = @(
            $files | Where-Object { $_.Extension -in @('.md', '.log') } | Sort-Object FullName | ForEach-Object {
                [ordered]@{
                    relative_path = $_.FullName.Substring($testRoot.Length + 1)
                    bytes = [int64]$_.Length
                    sha256 = File-Sha256 $_.FullName
                }
            }
        )
        $records += [ordered]@{
            run = $run.Name
            last_write_utc = $run.LastWriteTimeUtc.ToString('o')
            file_count = $files.Count
            total_bytes = [int64](($files | Measure-Object Length -Sum).Sum)
            json_count = @($files | Where-Object Extension -eq '.json').Count
            receipt_count = @($files | Where-Object { $_.FullName -match 'receipts' }).Count
            reports = $reportRecords
        }
    }
    $parent = Split-Path -Parent $Destination
    if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    [ordered]@{
        schema_version = 'italus.predeployment-test-run-index.v1'
        created_utc = [DateTime]::UtcNow.ToString('o')
        source_root = $testRoot
        run_count = $records.Count
        runs = $records
    } | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $Destination -Encoding UTF8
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

$relativeTargets = @(
    '.test_runs',
    '.pytest_cache',
    '.test-artifacts',
    'tmp\gemma3-4b-repair.gguf',
    'tmp\nli-moritz-base-int8-onnx',
    'tmp\nli-deberta-v3-base-onnx'
)
if ($IncludeRollbackBackups) {
    $relativeTargets += @(
        '.chapter_history_lock_ux_patch_rollback',
        '.chapter_reopen_enhancement_rollback',
        '.chapter_reopen_lock_scope_rollback',
        '.chapter_reopen_modal_theme_rollback',
        '.chapter_reopen_revalidation_repair_rollback',
        '.chapter_title_decorators_rollback',
        '.codex_patch_backups',
        '.compound_restriction_editorial_rollback',
        '.dashboard_active_plan_status_fix_rollback',
        '.italus_patch_backups',
        '.story_control_qualitative_contract_patch_rollback',
        '.validation_progress_restriction_pov_rollback',
        '.workspace_ux_consistency_patch_rollback'
    )
}

if (-not $EvidenceIndexPath) {
    $EvidenceIndexPath = Join-Path $root 'docs\testing\predeployment-test-runs-evidence-index.json'
}
if ($Mode -eq 'Apply') {
    Write-TestRunEvidence $root $EvidenceIndexPath
}

$freeBefore = (Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).Substring(0, 1))).Free
$targets = @()
foreach ($relative in $relativeTargets) {
    $candidate = [IO.Path]::GetFullPath((Join-Path $root $relative))
    $within = Is-WithinRoot $root $candidate
    if (-not $within) { throw "Refusing cleanup target outside workspace: $candidate" }
    if ($candidate -in @((Join-Path $root '.git'), (Join-Path $root '.venv'), (Join-Path $root 'data'), (Join-Path $root 'data\models\nli-deberta-v3-xsmall-onnx'))) {
        throw "Refusing protected cleanup target: $candidate"
    }
    $exists = Test-Path -LiteralPath $candidate
    $bytes = if ($exists) { Directory-Size $candidate } else { [int64]0 }
    $action = if ($exists) { 'would_remove' } else { 'missing' }
    if ($Mode -eq 'Apply' -and $exists) {
        $resolvedCandidate = (Resolve-Path -LiteralPath $candidate -ErrorAction Stop).Path
        if (-not (Is-WithinRoot $root $resolvedCandidate)) {
            throw "Resolved cleanup target escaped workspace: $resolvedCandidate"
        }
        Remove-Item -LiteralPath $resolvedCandidate -Recurse -Force -ErrorAction Stop
        if (Test-Path -LiteralPath $resolvedCandidate) { throw "Cleanup target still exists: $resolvedCandidate" }
        $action = 'removed'
    }
    $targets += [ordered]@{
        relative_path = $relative.Replace('\', '/')
        absolute_path = $candidate
        within_target_root = $within
        exists = $exists
        bytes = $bytes
        action = $action
    }
}

$freeAfter = (Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).Substring(0, 1))).Free
$manifestParent = Split-Path -Parent $ManifestPath
if ($manifestParent) { New-Item -ItemType Directory -Path $manifestParent -Force | Out-Null }
[ordered]@{
    schema_version = 'italus.predeployment-cleanup.v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    target_root = $root
    mode = $Mode
    include_rollback_backups = [bool]$IncludeRollbackBackups
    evidence_index = [IO.Path]::GetFullPath($EvidenceIndexPath)
    free_bytes_before = [int64]$freeBefore
    free_bytes_after = [int64]$freeAfter
    reclaimed_bytes_observed = [int64]($freeAfter - $freeBefore)
    targets = $targets
} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $ManifestPath -Encoding UTF8

Write-Output "CLEANUP_MODE=$Mode"
Write-Output "CLEANUP_MANIFEST=$([IO.Path]::GetFullPath($ManifestPath))"
if ($Mode -eq 'Apply') { Write-Output 'PREDEPLOYMENT_ARTIFACT_CLEANUP_APPLIED' } else { Write-Output 'PREDEPLOYMENT_ARTIFACT_CLEANUP_DRY_RUN' }

