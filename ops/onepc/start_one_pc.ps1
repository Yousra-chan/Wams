Write-Host "Starting Wadjabati Version24 on one PC..." -ForegroundColor Cyan
Write-Host "Do not use docker compose down -v unless you want to delete the databases." -ForegroundColor Yellow

docker compose up -d postgres-auth postgres-user postgres-assignment postgres-submission postgres-notification redis rabbitmq consul
Start-Sleep -Seconds 25

docker compose up -d auth-service
Start-Sleep -Seconds 12

docker compose up -d user-service assignment-service submission-service notification-service
Start-Sleep -Seconds 15

docker compose up -d cv-service notification-worker cv-identity-worker web-service traefik consul-register
Start-Sleep -Seconds 15

docker compose ps
Write-Host "Open the application: http://localhost:8000" -ForegroundColor Green
Write-Host "RabbitMQ dashboard:   http://localhost:15672  guest / guest" -ForegroundColor Green
Write-Host "Consul dashboard:     http://localhost:8500" -ForegroundColor Green
Write-Host "Traefik dashboard:    http://localhost:8080" -ForegroundColor Green
