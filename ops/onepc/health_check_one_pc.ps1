$urls = @(
  "http://localhost:8000/health/",
  "http://localhost:8001/health/",
  "http://localhost:8002/health/",
  "http://localhost:8003/health/",
  "http://localhost:8004/health/",
  "http://localhost:8005/health/",
  "http://localhost:8006/health/",
  "http://localhost:8006/api/cv/model-status/"
)

foreach ($url in $urls) {
  Write-Host "Checking $url" -ForegroundColor Cyan
  try {
    $r = Invoke-WebRequest -UseBasicParsing $url -TimeoutSec 10
    Write-Host "$($r.StatusCode) $($r.Content)" -ForegroundColor Green
  } catch {
    Write-Host "FAILED: $url" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
  }
}
