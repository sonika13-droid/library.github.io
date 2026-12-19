# Run from any directory. Closing the launcher stops its own child processes.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw "Install Python 3.13 and retry." }
}
& $python -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed." }
function Wait-LibraryService($process, $url) {
    foreach ($attempt in 1..60) {
        Start-Sleep -Milliseconds 500
        if ($process.HasExited) { throw "Service exited. Check ports 8000 and 8501." }
        try {
            $null = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
            return
        } catch { continue }
    }
    throw "Startup timed out at $url"
}
$backend = $null
$frontend = $null
try {
    foreach ($port in 8000,8501) {
        if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) {
            throw "Port $port is busy. Stop the previous instance first."
        }
    }
    $backend = Start-Process $python -ArgumentList "-m uvicorn api:app --host 127.0.0.1 --port 8000" -PassThru -WindowStyle Hidden
    Wait-LibraryService $backend "http://127.0.0.1:8000/health"
    $frontend = Start-Process $python -ArgumentList "-m streamlit run app.py --server.address 127.0.0.1 --server.port 8501" -PassThru -WindowStyle Hidden
    Wait-LibraryService $frontend "http://127.0.0.1:8501/_stcore/health"
    Start-Process "http://127.0.0.1:8501"
    Write-Host "Library ready. Press Ctrl+C to stop."
    while (!$backend.HasExited -and !$frontend.HasExited) { Start-Sleep 1 }
} finally {
    foreach ($service in $frontend,$backend) {
        if ($service -and !$service.HasExited) {
            taskkill.exe /PID $service.Id /T /F | Out-Null
        }
    }
}
