#!/usr/bin/env bash
set -euo pipefail
echo "Starting Wadjabati Version24 on one PC..."
echo "Do not use docker compose down -v unless you want to delete the databases."

docker compose up -d postgres-auth postgres-user postgres-assignment postgres-submission postgres-notification redis rabbitmq consul
sleep 25

docker compose up -d auth-service
sleep 12

docker compose up -d user-service assignment-service submission-service notification-service
sleep 15

docker compose up -d cv-service notification-worker cv-identity-worker web-service traefik consul-register
sleep 15

docker compose ps
echo "Open the application: http://localhost:8000"
echo "RabbitMQ dashboard:   http://localhost:15672  guest / guest"
echo "Consul dashboard:     http://localhost:8500"
echo "Traefik dashboard:    http://localhost:8080"
