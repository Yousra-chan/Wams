$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env.multipc"
$ConsulUrl = if ($env:CONSUL_URL) { $env:CONSUL_URL } else { "http://localhost:8500" }

if (!(Test-Path $EnvFile)) {
    Write-Error "Fichier manquant: $EnvFile"
}

$vars = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        $vars[$key.Trim()] = $value.Trim()
    }
}

function Register-WadjabatiService($id, $name, $address, $port, $path) {
    Write-Host "Enregistrement Consul: $name -> ${address}:${port}"
    $body = @{
        ID = $id
        Name = $name
        Address = $address
        Port = $port
        Tags = @("wadjabati", "docker", "multipc")
        Check = @{
            HTTP = "http://${address}:${port}${path}"
            Interval = "10s"
            Timeout = "3s"
        }
    } | ConvertTo-Json -Depth 6

    Invoke-RestMethod -Method Put -Uri "$ConsulUrl/v1/agent/service/register" -Body $body -ContentType "application/json" | Out-Null
}

Register-WadjabatiService "web-service-pc1" "web-service" $vars["PC1_IP"] 8000 "/health/"
Register-WadjabatiService "notification-service-pc1" "notification-service" $vars["PC1_IP"] 8005 "/health/"
Register-WadjabatiService "auth-service-pc2" "auth-service" $vars["PC2_IP"] 8001 "/health/"
Register-WadjabatiService "user-service-pc2" "user-service" $vars["PC2_IP"] 8002 "/health/"
Register-WadjabatiService "assignment-service-pc2" "assignment-service" $vars["PC2_IP"] 8003 "/health/"
Register-WadjabatiService "submission-service-pc3" "submission-service" $vars["PC3_IP"] 8004 "/health/"
Register-WadjabatiService "cv-service-pc3" "cv-service" $vars["PC3_IP"] 8006 "/health/"

Write-Host "Services enregistrés. Vérification :"
Invoke-RestMethod "$ConsulUrl/v1/catalog/services" | ConvertTo-Json -Depth 4
