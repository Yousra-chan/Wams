$ErrorActionPreference = "Continue"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env.multipc"
if (!(Test-Path $EnvFile)) { Write-Error "Fichier manquant: $EnvFile"; exit 1 }

$vars = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        $vars[$key.Trim()] = $value.Trim()
    }
}

$urls = @(
  "http://$($vars['PC1_IP']):8000/health/",
  "http://$($vars['PC1_IP']):8005/health/",
  "http://$($vars['PC2_IP']):8001/health/",
  "http://$($vars['PC2_IP']):8002/health/",
  "http://$($vars['PC2_IP']):8003/health/",
  "http://$($vars['PC3_IP']):8004/health/",
  "http://$($vars['PC3_IP']):8006/health/"
)

Write-Host "== Tests directs =="
foreach ($url in $urls) {
    try {
        Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5 | Out-Null
        Write-Host "$url : OK"
    } catch {
        Write-Host "$url : ECHEC"
    }
}

Write-Host "`n== Tests via Traefik PC1 =="
$traefikUrls = @(
  "http://$($vars['PC1_IP'])/",
  "http://$($vars['PC1_IP'])/api/auth/validate/",
  "http://$($vars['PC1_IP'])/api/users/departments/",
  "http://$($vars['PC1_IP'])/api/cv/health/"
)
foreach ($url in $traefikUrls) {
    try {
        $res = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
        Write-Host "$url : HTTP $($res.StatusCode)"
    } catch {
        if ($_.Exception.Response) {
            Write-Host "$url : HTTP $($_.Exception.Response.StatusCode.value__)"
        } else {
            Write-Host "$url : ECHEC"
        }
    }
}

Write-Host "`n== Consul =="
try {
    Invoke-RestMethod "http://$($vars['PC1_IP']):8500/v1/catalog/services" | ConvertTo-Json -Depth 4
} catch {
    Write-Host "Consul inaccessible"
}
