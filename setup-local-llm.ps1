# Optional 1-Click Local Neural LLM Setup (100% Free & Offline via Ollama)
Write-Host "Checking for Ollama..." -ForegroundColor Cyan
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Ollama via winget..." -ForegroundColor Yellow
    winget install --id Ollama.Ollama -e --accept-package-agreements --accept-source-agreements
}

Write-Host "Pulling Llama 3.2 (3B) model for VERITAS..." -ForegroundColor Cyan
ollama pull llama3.2

$envPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) ".env"
if (-not (Test-Path $envPath)) {
    Copy-Item (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) ".env.example") $envPath
}
Add-Content -Path $envPath -Value "`nLLM_PROVIDER=ollama`nOLLAMA_BASE_URL=http://localhost:11434`nOLLAMA_MODEL=llama3.2"
Write-Host "Done! Restart VERITAS backend to use local Llama 3.2." -ForegroundColor Green
