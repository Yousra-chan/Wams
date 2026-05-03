#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.multipc"
CONSUL_URL="${CONSUL_URL:-http://localhost:8500}"

read_env_value() {
  key="$1"
  grep -E "^[[:space:]]*$key=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f 2- | sed 's/^\"//; s/\"$//; s/^'\''//; s/'\''$//'
}

if [ ! -f "$ENV_FILE" ]; then
  echo "Fichier manquant: $ENV_FILE"
  exit 1
fi

PC1_IP="$(read_env_value PC1_IP)"
PC2_IP="$(read_env_value PC2_IP)"
PC3_IP="$(read_env_value PC3_IP)"

if [ -z "$PC1_IP" ] || [ -z "$PC2_IP" ] || [ -z "$PC3_IP" ]; then
  echo "PC1_IP, PC2_IP ou PC3_IP est manquant dans .env.multipc"
  exit 1
fi

register_service() {
  id="$1"; name="$2"; address="$3"; port="$4"; path="$5"
  echo "Enregistrement Consul: $name -> $address:$port"
  curl -fsS -X PUT "$CONSUL_URL/v1/agent/service/register" \
    -H "Content-Type: application/json" \
    -d "{\"ID\":\"$id\",\"Name\":\"$name\",\"Address\":\"$address\",\"Port\":$port,\"Tags\":[\"wadjabati\",\"docker\",\"multipc\"],\"Check\":{\"HTTP\":\"http://$address:$port$path\",\"Interval\":\"10s\",\"Timeout\":\"3s\"}}"
  echo
}

register_service "web-service-pc1" "web-service" "$PC1_IP" 8000 "/health/"
register_service "notification-service-pc1" "notification-service" "$PC1_IP" 8005 "/health/"
register_service "auth-service-pc2" "auth-service" "$PC2_IP" 8001 "/health/"
register_service "user-service-pc2" "user-service" "$PC2_IP" 8002 "/health/"
register_service "assignment-service-pc2" "assignment-service" "$PC2_IP" 8003 "/health/"
register_service "submission-service-pc3" "submission-service" "$PC3_IP" 8004 "/health/"
register_service "cv-service-pc3" "cv-service" "$PC3_IP" 8006 "/health/"

echo "Services enregistrés. Vérification :"
curl -fsS "$CONSUL_URL/v1/catalog/services"
echo
