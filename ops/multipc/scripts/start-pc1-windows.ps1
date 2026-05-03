$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
powershell -ExecutionPolicy Bypass -File ops\multipc\generate-traefik-dynamic.ps1
docker compose --env-file ops\multipc\.env.multipc -f ops\multipc\docker-compose.pc1.yml up -d --build
docker compose --env-file ops\multipc\.env.multipc -f ops\multipc\docker-compose.pc1.yml ps
