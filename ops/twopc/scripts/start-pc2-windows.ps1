$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..\..")
if (!(Test-Path ops\twopc\.env.twopc)) { Copy-Item ops\twopc\.env.twopc.example ops\twopc\.env.twopc; Write-Error "Renseignez ops\twopc\.env.twopc avant de relancer." }
if (!(Test-Path cv-service\cv\ml_models\facenet_finetuned.pth)) { Write-Warning "Modèle manquant: cv-service\cv\ml_models\facenet_finetuned.pth" }
docker compose --env-file ops\twopc\.env.twopc -f ops\twopc\docker-compose.pc2.yml up -d --build
docker compose --env-file ops\twopc\.env.twopc -f ops\twopc\docker-compose.pc2.yml ps
