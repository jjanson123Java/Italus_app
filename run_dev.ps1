param(
    [switch]$Restart
)

$ProjectRoot = $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

.\.venv\Scripts\Activate.ps1

Write-Host ""
Write-Host "==========================================="
Write-Host " Narrative Studio Development Server"
Write-Host "==========================================="
Write-Host ""

$ExistingListener = Get-NetTCPConnection `
    -LocalPort 8010 `
    -State Listen `
    -ErrorAction SilentlyContinue |
    Select-Object -First 1

if ($null -ne $ExistingListener) {
    if (-not $Restart) {
        Write-Error "Port 8010 is already in use. Run .\run_dev.ps1 -Restart to restart this project's Italus backend."
        exit 1
    }

    $ExpectedPython = [System.IO.Path]::GetFullPath(
        (Join-Path $ProjectRoot ".venv\Scripts\python.exe")
    )
    $PortOwner = Get-Process -Id $ExistingListener.OwningProcess -ErrorAction SilentlyContinue
    $OwnerPath = if ($null -ne $PortOwner) { $PortOwner.Path } else { $null }
    $OwnerRecord = Get-CimInstance Win32_Process `
        -Filter "ProcessId=$($ExistingListener.OwningProcess)" `
        -ErrorAction SilentlyContinue
    $OwnerCommand = if ($null -ne $OwnerRecord) { [string]$OwnerRecord.CommandLine } else { "" }
    $OwnerRunsItalusUvicorn = (
        $OwnerCommand -match '(?i)(?:^|\s)-m\s+uvicorn(?:\.main)?\s+app\.api\.main:app(?:\s|$)' -and
        $OwnerCommand -match '(?i)(?:^|\s)--port\s+8010(?:\s|$)'
    )
    $OwnerMatchesItalus = (
        $OwnerRunsItalusUvicorn -or
        (
            -not [string]::IsNullOrWhiteSpace($OwnerPath) -and
            [System.IO.Path]::GetFullPath($OwnerPath) -eq $ExpectedPython
        )
    )

    if (-not $OwnerMatchesItalus) {
        # A development server that is already shutting down can disappear
        # between the TCP query and the process lookup. Give that transient
        # listener time to release the port before treating it as unrelated.
        $TransientDeadline = (Get-Date).AddSeconds(5)
        do {
            Start-Sleep -Milliseconds 250
            $ExistingListener = Get-NetTCPConnection `
                -LocalPort 8010 `
                -State Listen `
                -ErrorAction SilentlyContinue |
                Select-Object -First 1
        } while ($null -ne $ExistingListener -and (Get-Date) -lt $TransientDeadline)

        if ($null -ne $ExistingListener) {
            $DiagnosticCommand = if ([string]::IsNullOrWhiteSpace($OwnerCommand)) {
                "command line unavailable"
            } else {
                $OwnerCommand
            }
            Write-Error "Port 8010 belongs to an unrelated process (PID $($ExistingListener.OwningProcess); $DiagnosticCommand). Italus did not stop it."
            exit 1
        }
        Write-Host "The previous listener finished shutting down; port 8010 is now available."
    } else {
        Write-Host "Stopping the existing Italus backend (PID $($ExistingListener.OwningProcess))..."
        Stop-Process -Id $ExistingListener.OwningProcess -Force
        $Deadline = (Get-Date).AddSeconds(10)
        do {
            Start-Sleep -Milliseconds 250
            $ExistingListener = Get-NetTCPConnection `
                -LocalPort 8010 `
                -State Listen `
                -ErrorAction SilentlyContinue |
                Select-Object -First 1
        } while ($null -ne $ExistingListener -and (Get-Date) -lt $Deadline)

        if ($null -ne $ExistingListener) {
            Write-Error "The previous Italus backend did not release port 8010 within 10 seconds."
            exit 1
        }
    }
}

python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8010

Start-Process "http://127.0.0.1:8010"
