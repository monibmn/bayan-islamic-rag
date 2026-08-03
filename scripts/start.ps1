$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example. Add your Gemini key and replace local secrets." }
docker compose up -d --build
docker compose ps
