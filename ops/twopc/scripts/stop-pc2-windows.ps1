Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
docker compose --env-file ops\twopc\.env.twopc -f ops\twopc\docker-compose.pc2.yml down
