param(
    [Parameter(Mandatory = $true)]
    [string]$SourceRoot,

    [string]$TargetRoot = "data\models\nli-deberta-v3-xsmall-onnx"
)

$ErrorActionPreference = "Stop"
$workspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$source = (Resolve-Path -LiteralPath $SourceRoot).Path
$target = [System.IO.Path]::GetFullPath((Join-Path $workspaceRoot $TargetRoot))
$allowedRoot = [System.IO.Path]::GetFullPath((Join-Path $workspaceRoot "data\models"))

if (-not $target.StartsWith($allowedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "TargetRoot must remain inside $allowedRoot"
}

$files = @(
    "tokenizer.json",
    "config.json",
    "onnx\model_int8.onnx"
)

foreach ($relative in $files) {
    $sourcePath = Join-Path $source $relative
    if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
        throw "Required semantic entailment asset is missing: $sourcePath"
    }
}

New-Item -ItemType Directory -Force -Path $target | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $target "onnx") | Out-Null

foreach ($relative in $files) {
    $sourcePath = Join-Path $source $relative
    $targetPath = Join-Path $target $relative
    Copy-Item -LiteralPath $sourcePath -Destination $targetPath -Force
    $sourceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $sourcePath).Hash
    $targetHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $targetPath).Hash
    if ($sourceHash -ne $targetHash) {
        throw "Semantic entailment asset verification failed: $relative"
    }
}

Write-Host "LOCAL SEMANTIC ENTAILMENT MODEL INSTALLED"
Write-Host "TARGET: $target"
