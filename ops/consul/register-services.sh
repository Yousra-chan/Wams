#!/bin/sh
set -eu

CONSUL_URL="http://consul:8500"

wait_http() {
  url="$1"
  name="$2"
  echo "Waiting for $name ($url) ..."
  until curl -fsS "$url" >/dev/null 2>&1; do
    sleep 2
  done
}

register_service() {
  id="$1"
  name="$2"
  address="$3"
  port="$4"
  health_path="$5"

  cat > "/tmp/${id}.json" <<EOF
{
  "ID": "${id}",
  "Name": "${name}",
  "Address": "${address}",
  "Port": ${port},
  "Tags": ["wadjabati", "microservice"],
  "Check": {
    "HTTP": "http://${address}:${port}${health_path}",
    "Interval": "10s",
    "Timeout": "3s"
  }
}
EOF

  curl -fsS --request PUT --data @"/tmp/${id}.json"     "${CONSUL_URL}/v1/agent/service/register" >/dev/null
  echo "Registered ${name} -> ${address}:${port}"
}

while true; do
  wait_http "${CONSUL_URL}/v1/status/leader" "Consul"

  register_service "auth-service" "auth-service" "auth-service" 8000 "/health/"
  register_service "user-service" "user-service" "user-service" 8000 "/health/"
  register_service "assignment-service" "assignment-service" "assignment-service" 8000 "/health/"
  register_service "submission-service" "submission-service" "submission-service" 8000 "/health/"
  register_service "notification-service" "notification-service" "notification-service" 8000 "/health/"
  register_service "web-service" "web-service" "web-service" 8000 "/health/"
  register_service "cv-service" "cv-service" "cv-service" 8000 "/health/"

  sleep 60
done
