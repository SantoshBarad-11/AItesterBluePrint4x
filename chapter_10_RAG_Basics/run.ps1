# Starts the Chapter 10 RAG explorer: FastAPI backend (8000) + Vite UI (5174).
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "Backend venv not found at $python. Run:`n  py -3.10 -m venv backend\.venv`n  backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt"
}

if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host 'Installing frontend dependencies...'
    Push-Location $frontend
    npm install
    Pop-Location
}

$env:PYTHONIOENCODING = 'utf-8'
Start-Process -FilePath $python `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000' `
    -WorkingDirectory $backend
Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'dev' -WorkingDirectory $frontend

Write-Host 'Backend API : http://127.0.0.1:8000/api/health'
Write-Host 'Explorer UI : http://localhost:5174'
Write-Host 'The PDF is indexed automatically on first backend start.'
