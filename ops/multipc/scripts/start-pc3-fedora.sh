#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT_DIR"
if [ ! -f ops/multipc/.env.multipc ]; then
  echo "Fichier ops/multipc/.env.multipc manquant. Copiez .env.multipc.example puis renseignez les IP." >&2
  exit 1
fi
if [ ! -f cv-service/cv/ml_models/facenet_finetuned.pth ]; then
  echo "ATTENTION: modèle manquant: cv-service/cv/ml_models/facenet_finetuned.pth" >&2
  echo "Copiez le .pth exporté depuis Kaggle/Colab avant de tester l'identification." >&2
fi
docker compose --env-file ops/multipc/.env.multipc -f ops/multipc/docker-compose.pc3.yml up -d --build
docker compose --env-file ops/multipc/.env.multipc -f ops/multipc/docker-compose.pc3.yml ps
