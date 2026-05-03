#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT_DIR"
if [ ! -f ops/twopc/.env.twopc ]; then
  cp ops/twopc/.env.twopc.example ops/twopc/.env.twopc
  echo "Renseignez ops/twopc/.env.twopc avant de relancer." >&2
  exit 1
fi
if [ ! -f cv-service/cv/ml_models/facenet_finetuned.pth ]; then
  echo "ATTENTION: modèle manquant: cv-service/cv/ml_models/facenet_finetuned.pth" >&2
fi
docker compose --env-file ops/twopc/.env.twopc -f ops/twopc/docker-compose.pc2.yml up -d --build
docker compose --env-file ops/twopc/.env.twopc -f ops/twopc/docker-compose.pc2.yml ps
