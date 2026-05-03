$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env.twopc"
$Template = Join-Path $ScriptDir "traefik\dynamic-services.template.yml"
$OutDir = Join-Path $ScriptDir "traefik\dynamic"
$OutFile = Join-Path $OutDir "dynamic-services.yml"

if (!(Test-Path $EnvFile)) { Write-Error "Fichier manquant: $EnvFile" }
if (!(Test-Path $Template)) { Write-Error "Template manquant: $Template" }

$vars = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        $vars[$key.Trim()] = $value.Trim().Trim('"').Trim("'")
    }
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$content = Get-Content $Template -Raw
$content = $content.Replace("__PC1_IP__", $vars["PC1_IP"])
$content = $content.Replace("__PC2_IP__", $vars["PC2_IP"])
Set-Content -Path $OutFile -Value $content -Encoding UTF8
Write-Host "Traefik dynamic config generated: $OutFile"
