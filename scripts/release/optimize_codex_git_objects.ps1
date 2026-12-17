[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TargetRoot,

    [Parameter(Mandatory = $true)]
    [string]$BundlePath,

    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,

    [ValidateSet('DryRun', 'Apply')]
    [string]$Mode = 'DryRun'
)

$ErrorActionPreference = "Stop"

function Git-Lines([string]$Root, [string[]]$Arguments) {
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = @(& git -c core.longpaths=true -C $Root @Arguments 2>&1 | ForEach-Object { $_.ToString() })
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($exitCode -ne 0) {
        throw "git $($Arguments -join ' ') failed with exit code $exitCode`n$($output -join "`n")"
    }
    return $output
}

function Ref-Map([string]$Root, [string[]]$Prefixes) {
    $arguments = @('for-each-ref', '--format=%(refname)|%(objectname)') + $Prefixes
    $map = [ordered]@{}
    foreach ($line in @(Git-Lines $Root $arguments)) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        $parts = $line -split '\|', 2
        if ($parts.Count -eq 2) { $map[$parts[0]] = $parts[1] }
    }
    return $map
}

function Map-Lines($Map) {
    return @($Map.Keys | Sort-Object | ForEach-Object { "$_|$($Map[$_])" })
}

function Text-Sha256([string[]]$Lines) {
    $text = ($Lines | Sort-Object) -join "`n"
    $bytes = [Text.Encoding]::UTF8.GetBytes($text)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($algorithm.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant() }
    finally { $algorithm.Dispose() }
}

$root = (Resolve-Path -LiteralPath $TargetRoot -ErrorAction Stop).Path.TrimEnd('\')
$requiredMarkers = @(
    (Join-Path $root '.git'),
    (Join-Path $root 'app\services'),
    (Join-Path $root 'frontend\workspace.js'),
    (Join-Path $root 'run_dev.ps1')
)
if ($requiredMarkers | Where-Object { -not (Test-Path -LiteralPath $_) }) {
    throw "Italus workspace markers were not found under: $root"
}
$bundle = (Resolve-Path -LiteralPath $BundlePath -ErrorAction Stop).Path
if (-not (Test-Path -LiteralPath $bundle -PathType Leaf)) { throw "Git bundle is missing: $bundle" }
Git-Lines $root @('bundle', 'verify', $bundle) | Out-Null

$headBefore = (Git-Lines $root @('rev-parse', 'HEAD') | Select-Object -First 1)
$protectedBefore = Ref-Map $root @('refs/heads', 'refs/remotes', 'refs/tags')
$codexBefore = Ref-Map $root @('refs/codex/turn-diffs')
$countBefore = @(Git-Lines $root @('count-objects', '-vH'))
$drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($root))
$freeBefore = [int64]$drive.AvailableFreeSpace
$previousPreference = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    $unreachableBefore = @(
        & git -c core.longpaths=true -C $root fsck --unreachable --no-reflogs 2>&1 |
            ForEach-Object { $_.ToString() } |
            Where-Object { $_ -match '^(unreachable|dangling) ' }
    )
}
finally { $ErrorActionPreference = $previousPreference }

$deleted = @()
if ($Mode -eq 'Apply') {
    foreach ($refName in @($codexBefore.Keys)) {
        $expectedObject = [string]$codexBefore[$refName]
        Git-Lines $root @('update-ref', '-d', $refName, $expectedObject) | Out-Null
        $deleted += [ordered]@{ ref = $refName; object = $expectedObject }
    }
    Git-Lines $root @('reflog', 'expire', '--expire=now', '--all') | Out-Null
    Git-Lines $root @('gc', '--prune=now') | Out-Null
}

$headAfter = (Git-Lines $root @('rev-parse', 'HEAD') | Select-Object -First 1)
$protectedAfter = Ref-Map $root @('refs/heads', 'refs/remotes', 'refs/tags')
$codexAfter = Ref-Map $root @('refs/codex/turn-diffs')
$countAfter = @(Git-Lines $root @('count-objects', '-vH'))
$protectedUnchanged = ((Map-Lines $protectedBefore) -join "`n") -eq ((Map-Lines $protectedAfter) -join "`n")
if ($headBefore -ne $headAfter) { throw "Git HEAD changed during optimization" }
if (-not $protectedUnchanged) { throw "A protected branch, remote, or tag changed during optimization" }
if ($Mode -eq 'Apply' -and $codexAfter.Count -ne 0) { throw "Codex turn-diff refs remain after optimization" }

$drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($root))
$freeAfter = [int64]$drive.AvailableFreeSpace
$manifestParent = Split-Path -Parent $ManifestPath
if ($manifestParent) { New-Item -ItemType Directory -Path $manifestParent -Force | Out-Null }
[ordered]@{
    schema_version = 'italus.codex-git-object-cleanup.v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    target_root = $root
    mode = $Mode
    bundle_path = $bundle
    head_before = $headBefore
    head_after = $headAfter
    protected_refs_unchanged = $protectedUnchanged
    codex_refs_before = @($codexBefore.Keys | Sort-Object | ForEach-Object { [ordered]@{ ref = $_; object = $codexBefore[$_] } })
    codex_refs_after = @($codexAfter.Keys | Sort-Object | ForEach-Object { [ordered]@{ ref = $_; object = $codexAfter[$_] } })
    deleted_codex_ref_count = $deleted.Count
    deleted_codex_refs = $deleted
    unreachable_before_count = $unreachableBefore.Count
    unreachable_before_sha256 = Text-Sha256 $unreachableBefore
    unreachable_before_sample = @($unreachableBefore | Select-Object -First 50)
    count_objects_before = $countBefore
    count_objects_after = $countAfter
    free_bytes_before = $freeBefore
    free_bytes_after = $freeAfter
    reclaimed_bytes_observed = [int64]($freeAfter - $freeBefore)
} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $ManifestPath -Encoding UTF8

Write-Output "GIT_CLEANUP_MODE=$Mode"
Write-Output "CODEX_REFS=$($codexBefore.Count)"
Write-Output "GIT_CLEANUP_MANIFEST=$([IO.Path]::GetFullPath($ManifestPath))"
if ($Mode -eq 'Apply') { Write-Output 'CODEX_GIT_OBJECT_CLEANUP_APPLIED' } else { Write-Output 'CODEX_GIT_OBJECT_CLEANUP_DRY_RUN' }

