# Run .\run.ps1 for the library or .\run.ps1 -Demo for a separate sample register.
[CmdletBinding()]
param([switch]$Demo, [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
$apiPort = if ($Demo) { 8001 } else { 8000 }
$uiPort = if ($Demo) { 8502 } else { 8501 }
$apiUrl = "http://127.0.0.1:$apiPort"
$uiUrl = "http://127.0.0.1:$uiPort"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

function Wait-LibraryService($process, $url) {
    foreach ($attempt in 1..60) {
        Start-Sleep -Milliseconds 500
        if ($process.HasExited) { throw "Service exited while starting $url. Check the project dependencies and ports." }
        try {
            $null = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
            return
        } catch { continue }
    }
    throw "Startup timed out at $url"
}

$previous = $env:LIBRARY_DEMO
$backend = $null
$frontend = $null
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:LIBRARY_DEMO = if ($Demo) { "1" } else { "0" }
    foreach ($port in $apiPort,$uiPort) {
        if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) {
            throw "Port $port is busy. Check for an existing instance at $uiUrl."
        }
    }
    if (!(Test-Path -LiteralPath $python)) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw "Install Python 3.13 and retry." }
    }
    & $python -m pip install --disable-pip-version-check -q -r requirements.txt
    if ($LASTEXITCODE) { throw "Dependency installation failed." }
    $backend = Start-Process $python -ArgumentList "-m uvicorn api:app --host 127.0.0.1 --port $apiPort" -PassThru -WindowStyle Hidden
    Wait-LibraryService $backend "$apiUrl/health"
    if ($Demo) {
        & $python seed.py --demo
        if ($LASTEXITCODE) { throw "Demo data could not be prepared." }
    }
    $frontend = Start-Process $python -ArgumentList "-m streamlit run app.py --server.address 127.0.0.1 --server.port $uiPort" -PassThru -WindowStyle Hidden
    Wait-LibraryService $frontend "$uiUrl/_stcore/health"
    if (!$NoBrowser) { Start-Process $uiUrl }
    Write-Host "Ready at $uiUrl. Press Ctrl+C to stop."
    while (!$backend.HasExited -and !$frontend.HasExited) { Start-Sleep 1 }
} finally {
    foreach ($service in $frontend,$backend) {
        if ($service -and !$service.HasExited) {
            taskkill.exe /PID $service.Id /T /F | Out-Null
        }
    }
    $env:LIBRARY_DEMO = $previous
    Pop-Location
}
