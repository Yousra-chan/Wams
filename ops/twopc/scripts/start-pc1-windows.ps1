$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
if (!(Test-Path ops\twopc\.env.twopc)) { Copy-Item ops\twopc\.env.twopc.example ops\twopc\.env.twopc; Write-Error "Renseignez ops\twopc\.env.twopc avant de relancer." }
powershell -ExecutionPolicy Bypass -File ops\twopc\generate-traefik-dynamic.ps1
docker compose --env-file ops\twopc\.env.twopc -f ops\twopc\docker-compose.pc1.yml up -d --build
docker compose --env-file ops\twopc\.env.twopc -f ops\twopc\docker-compose.pc1.yml ps
