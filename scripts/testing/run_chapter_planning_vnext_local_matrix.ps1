param(
    [string]$TargetRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$PythonPath = "",
    [string]$ProjectsRoot = "",
    [string]$GenerationId = "",
    [switch]$IncludeHttp
)

$ErrorActionPreference = "Stop"
$python = if ($PythonPath) { $PythonPath } else { Join-Path $TargetRoot ".venv\Scripts\python.exe" }
if (-not (Test-Path -LiteralPath $python)) {
    throw "Italus Python environment was not found: $python"
}

Push-Location $TargetRoot
try {
    & $python -m unittest `
        tests.test_chapter_planning_vnext_validation_matrix `
        tests.test_semantic_assertion_authoritative_pipeline `
        tests.test_assertion_bound_semantic_routing `
        tests.test_semantic_validation_v2_architecture `
        tests.test_generation_enforcement_regressions `
        tests.test_chapter_direction_validation `
        tests.test_chapter_direction_validation_ui `
        tests.test_reopen_direction_impact `
        tests.test_reopen_downstream_knowledge_refresh `
        tests.test_chapter_direction_generation_projection `
        tests.test_chapter_direction_compilation `
        tests.test_chapter_direction_contract `
        -q
    if ($LASTEXITCODE -ne 0) {
        throw "Chapter Planning vNext deterministic matrix failed."
    }

    if ($IncludeHttp) {
        if (-not $ProjectsRoot -or -not $GenerationId) {
            throw "-IncludeHttp requires -ProjectsRoot and -GenerationId."
        }
        & $python tests\run_isolated_http_matrix.py `
            --projects-root $ProjectsRoot `
            --script tests\http_chapter4_vnext_matrix_e2e.py `
            --generation $GenerationId `
            --port 8011
        if ($LASTEXITCODE -ne 0) {
            throw "Chapter Planning vNext isolated HTTP matrix failed."
        }
    }

    Write-Host "CHAPTER PLANNING VNEXT LOCAL MATRIX PASS"
    Write-Host "LIVE BILLABLE PROVIDER CALLS: NONE"
}
finally {
    Pop-Location
}
