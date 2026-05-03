#!/usr/bin/env bash
set -e

for url in \
  http://localhost:8000/health/ \
  http://localhost:8001/health/ \
  http://localhost:8002/health/ \
  http://localhost:8003/health/ \
  http://localhost:8004/health/ \
  http://localhost:8005/health/ \
  http://localhost:8006/health/ \
  http://localhost:8006/api/cv/model-status/
do
  echo "Checking $url"
  curl -fsS "$url" || true
  echo
 done
