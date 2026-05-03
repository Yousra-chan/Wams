$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env.multipc"
$Template = Join-Path $ScriptDir "traefik\dynamic-services.template.yml"
$Output = Join-Path $ScriptDir "traefik\dynamic\services.yml"

if (!(Test-Path $EnvFile)) {
    Write-Error "Fichier manquant: $EnvFile. Copiez .env.multipc.example vers .env.multipc puis renseignez les IP."
}

$vars = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        $vars[$key.Trim()] = $value.Trim()
    }
}

foreach ($key in @("PC1_IP", "PC2_IP", "PC3_IP")) {
    if (!$vars.ContainsKey($key) -or [string]::IsNullOrWhiteSpace($vars[$key])) {
        Write-Error "$key manquant dans .env.multipc"
    }
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output) | Out-Null
$content = Get-Content $Template -Raw
$content = $content.Replace("__PC1_IP__", $vars["PC1_IP"])
$content = $content.Replace("__PC2_IP__", $vars["PC2_IP"])
$content = $content.Replace("__PC3_IP__", $vars["PC3_IP"])
Set-Content -Path $Output -Value $content -Encoding UTF8

Write-Host "Configuration Traefik générée : $Output"
Write-Host "PC1=$($vars['PC1_IP']), PC2=$($vars['PC2_IP']), PC3=$($vars['PC3_IP'])"
