#!/usr/bin/env sh
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.multipc"

read_env_value() {
  key="$1"
  grep -E "^[[:space:]]*$key=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f 2- | sed 's/^\"//; s/\"$//; s/^'\''//; s/'\''$//'
}

if [ ! -f "$ENV_FILE" ]; then echo "Fichier manquant: $ENV_FILE"; exit 1; fi
PC1_IP="$(read_env_value PC1_IP)"
PC2_IP="$(read_env_value PC2_IP)"
PC3_IP="$(read_env_value PC3_IP)"

echo "== Tests directs =="
for url in \
  "http://$PC1_IP:8000/health/" \
  "http://$PC1_IP:8005/health/" \
  "http://$PC2_IP:8001/health/" \
  "http://$PC2_IP:8002/health/" \
  "http://$PC2_IP:8003/health/" \
  "http://$PC3_IP:8004/health/" \
  "http://$PC3_IP:8006/health/"; do
  printf "%-45s" "$url"
  if curl -fsS "$url" >/dev/null; then echo "OK"; else echo "ECHEC"; fi
done

echo "\n== Tests via Traefik PC1 =="
for url in \
  "http://$PC1_IP/" \
  "http://$PC1_IP/api/auth/validate/" \
  "http://$PC1_IP/api/users/departments/" \
  "http://$PC1_IP/api/cv/health/"; do
  printf "%-45s" "$url"
  code="$(curl -s -o /dev/null -w '%{http_code}' "$url" || true)"
  echo "HTTP $code"
done

echo "\n== Consul =="
curl -fsS "http://$PC1_IP:8500/v1/catalog/services" || true
echo
