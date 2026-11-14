# QABuddy.ai - start the API and the UI locally.
#
#   .\run.ps1                 start API (:8012) + UI (:5175)
#   .\run.ps1 -Ingest         index new or changed files first, then start
#   .\run.ps1 -Recreate       wipe the index and re-embed everything, then start
#   .\run.ps1 -List           show the source registry

param(
    [switch]$Ingest,
    [switch]$Recreate,
    [switch]$List,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "The backend virtual environment is missing. Create it once with:" -ForegroundColor Yellow
    Write-Host "  cd `"$backend`""
    Write-Host '  py -3.10 -m venv .venv'
    Write-Host '  .\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu'
    Write-Host '  .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    exit 1
}

if (-not (Test-Path (Join-Path $backend ".env"))) {
    Copy-Item (Join-Path $backend ".env.example") (Join-Path $backend ".env")
    Write-Host "Created backend\.env from the example - add an API key there for written answers." -ForegroundColor Yellow
}

$tokenSet = (Get-Content (Join-Path $backend ".env") | Select-String '^QABUDDY_API_TOKEN=.+').Count -gt 0
if (-not $tokenSet) {
    Write-Host "Note: QABUDDY_API_TOKEN is empty, so the API is open. That is fine on localhost only;" -ForegroundColor DarkYellow
    Write-Host "      set it before the droplet is reachable from the network." -ForegroundColor DarkYellow
}

if ($List) {
    & $python (Join-Path $backend "ingest.py") --list
    exit $LASTEXITCODE
}

if ($Ingest -or $Recreate) {
    $arguments = @((Join-Path $backend "ingest.py"))
    if ($Recreate) { $arguments += "--recreate" }
    Push-Location $backend
    try { & $python $arguments } finally { Pop-Location }
}

Write-Host "Starting API on http://127.0.0.1:8012 ..." -ForegroundColor Cyan
Start-Process -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8012") `
    -WorkingDirectory $backend

Write-Host "Starting UI on http://127.0.0.1:5175 ..." -ForegroundColor Cyan
Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $frontend

if (-not $NoBrowser) {
    Start-Sleep -Seconds 6
    Start-Process "http://127.0.0.1:5175/"
}
