#!/usr/bin/env sh
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.twopc"
CONSUL_URL="${CONSUL_URL:-http://localhost:8500}"
read_env_value() { key="$1"; grep -E "^[[:space:]]*$key=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f 2- | sed 's/^"//; s/"$//; s/^'"'"'//; s/'"'"'$//'; }
[ -f "$ENV_FILE" ] || { echo "Fichier manquant: $ENV_FILE" >&2; exit 1; }
PC1_IP="$(read_env_value PC1_IP)"
PC2_IP="$(read_env_value PC2_IP)"
register_service() {
  id="$1"; name="$2"; address="$3"; port="$4"; path="$5"
  echo "Enregistrement Consul: $name -> $address:$port"
  cat > "/tmp/${id}.json" <<JSON
{
  "ID": "$id",
  "Name": "$name",
  "Address": "$address",
  "Port": $port,
  "Tags": ["wadjabati", "docker", "twopc"],
  "Check": {"HTTP": "http://${address}:${port}${path}", "Interval": "10s", "Timeout": "3s"}
}
JSON
  curl -fsS --request PUT --data @"/tmp/${id}.json" "$CONSUL_URL/v1/agent/service/register" >/dev/null
}
register_service "web-service-pc1" "web-service" "$PC1_IP" 8000 "/health/"
register_service "auth-service-pc1" "auth-service" "$PC1_IP" 8001 "/health/"
register_service "user-service-pc1" "user-service" "$PC1_IP" 8002 "/health/"
register_service "assignment-service-pc1" "assignment-service" "$PC1_IP" 8003 "/health/"
register_service "notification-service-pc1" "notification-service" "$PC1_IP" 8005 "/health/"
register_service "submission-service-pc2" "submission-service" "$PC2_IP" 8004 "/health/"
register_service "cv-service-pc2" "cv-service" "$PC2_IP" 8006 "/health/"
echo "Services enregistrés. Vérification :"
curl -fsS "$CONSUL_URL/v1/catalog/services" || true
echo
