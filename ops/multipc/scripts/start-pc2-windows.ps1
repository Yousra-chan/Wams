$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
docker compose --env-file ops\multipc\.env.multipc -f ops\multipc\docker-compose.pc2.yml up -d --build
docker compose --env-file ops\multipc\.env.multipc -f ops\multipc\docker-compose.pc2.yml ps
