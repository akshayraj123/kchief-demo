$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "[1/4] Checking Python..." -ForegroundColor Cyan
$py = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $py) { throw "python.exe not found in PATH. Install Python 3.10+." }
Write-Host "       OK: $($py.Source)" -ForegroundColor Green

$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$useVenv = Test-Path $venvPy
if ($useVenv) {
  Write-Host "[2/4] Found .venv — activating" -ForegroundColor Cyan
  $pythonExe = $venvPy
} else {
  Write-Host "[2/4] No .venv found — using global python" -ForegroundColor DarkYellow
  $pythonExe = "python.exe"
}

Write-Host "[3/4] Opening browser in 5s..." -ForegroundColor Cyan
Start-Job -ScriptBlock { Start-Sleep 5; Start-Process "http://127.0.0.1:8000/index.html" } | Out-Null

Write-Host "[4/4] Starting AMS server — http://127.0.0.1:8000  (Ctrl+C to stop)" -ForegroundColor Green
Set-Location (Join-Path $PSScriptRoot "app")
& $pythonExe -m uvicorn main:app --host 127.0.0.1 --port 8000
