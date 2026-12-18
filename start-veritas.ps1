# One-click VERITAS Full-Stack Launcher (Backend + Frontend)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"
$venvPython = Join-Path $backendDir ".venv\Scripts\python.exe"

Write-Host "Starting VERITAS Backend on http://127.0.0.1:8008 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$backendDir'; & '$venvPython' -m uvicorn main:app --reload --host 127.0.0.1 --port 8008"

Write-Host "Starting VERITAS Frontend on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PATH = 'C:\Program Files\nodejs;' + `$env:PATH; Set-Location '$frontendDir'; npm run dev"
