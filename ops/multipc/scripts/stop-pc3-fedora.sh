#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT_DIR"
docker compose --env-file ops/multipc/.env.multipc -f ops/multipc/docker-compose.pc3.yml down
