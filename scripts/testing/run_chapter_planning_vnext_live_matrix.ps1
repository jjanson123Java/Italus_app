param(
    [string]$TargetRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [Parameter(Mandatory=$true)][string]$ProjectsRoot,
    [string]$ProjectId = "italus-saga",
    [int]$BookNumber = 1,
    [int]$ChapterNumber = 4,
    [decimal]$MaxCostUsd = 0.50,
    [int]$Port = 8011,
    [string]$PythonPath = "",
    [string]$OutputPath = "",
    [string]$Scenario = "",
    [switch]$ConfirmLiveProviderCalls
)

$ErrorActionPreference = "Stop"
if ($Port -eq 8010) { throw "The live acceptance harness refuses production port 8010." }
$python = if ($PythonPath) { $PythonPath } else { Join-Path $TargetRoot ".venv\Scripts\python.exe" }
if (-not (Test-Path -LiteralPath $python)) { throw "Italus Python environment was not found: $python" }
$projectPath = Join-Path $ProjectsRoot $ProjectId
if (-not (Test-Path -LiteralPath $projectPath)) { throw "Isolated project was not found: $projectPath" }
if (-not $OutputPath) {
    $OutputPath = Join-Path $TargetRoot "docs\testing\chapter-planning-vnext-live-observation.json"
}

Push-Location $TargetRoot
try {
    & $python -m unittest tests.test_chapter_planning_vnext_live_receipts -q
    if ($LASTEXITCODE -ne 0) { throw "Live receipt assertions failed before provider preflight." }

    $environment = @{
        ITALUS_TEST_PROJECTS_ROOT = (Resolve-Path $ProjectsRoot).Path
        ITALUS_SEMANTIC_VALIDATION_MODEL = "gemma3:4b"
        ITALUS_SEMANTIC_EMBEDDING_MODEL = "nomic-embed-text"
        ITALUS_CHAPTER_PLANNING_VNEXT = "on"
    }
    foreach ($entry in $environment.GetEnumerator()) {
        Set-Item -Path ("Env:" + $entry.Key) -Value $entry.Value
    }
    $server = Start-Process -FilePath $python -ArgumentList @(
        "-m", "tests.http_isolated_server", "--port", "$Port"
    ) -WorkingDirectory $TargetRoot -WindowStyle Hidden -PassThru
    try {
        $deadline = (Get-Date).AddSeconds(45)
        do {
            if ($server.HasExited) { throw "Isolated HTTP server exited with $($server.ExitCode)." }
            try {
                $null = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2 -UseBasicParsing
                $ready = $true
            } catch {
                Start-Sleep -Milliseconds 250
            }
        } until ($ready -or (Get-Date) -gt $deadline)
        if (-not $ready) { throw "Isolated HTTP server did not become ready." }

        $arguments = @(
            "tests\http_chapter_planning_vnext_live_e2e.py",
            "--base-url", "http://127.0.0.1:$Port",
            "--projects-root", (Resolve-Path $ProjectsRoot).Path,
            "--project", $ProjectId,
            "--book", "$BookNumber",
            "--chapter", "$ChapterNumber",
            "--max-cost-usd", "$MaxCostUsd",
            "--output", $OutputPath
        )
        if ($ConfirmLiveProviderCalls) { $arguments += "--execute" }
        if ($Scenario) { $arguments += @("--scenario", $Scenario) }
        & $python @arguments
        if ($LASTEXITCODE -ne 0) { throw "Chapter Planning vNext live workflow failed." }
    }
    finally {
        if ($server -and -not $server.HasExited) {
            Stop-Process -Id $server.Id -Force
            $server.WaitForExit()
        }
    }
}
finally {
    Pop-Location
}

if ($ConfirmLiveProviderCalls) {
    Write-Host "CHAPTER PLANNING VNEXT LIVE CALL COMPLETE"
} else {
    Write-Host "CHAPTER PLANNING VNEXT LIVE PREFLIGHT COMPLETE; NO BILLABLE CALL MADE"
}
