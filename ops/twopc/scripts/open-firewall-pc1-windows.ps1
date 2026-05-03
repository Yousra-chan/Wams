# Exécuter PowerShell en administrateur sur PC1 Windows.
New-NetFirewallRule -DisplayName "Wadjabati PC1 Two-PC" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 80,8080,8500,5672,15672,6379,8000,8001,8002,8003,8005 -ErrorAction SilentlyContinue
Write-Host "Règles pare-feu PC1 ajoutées ou déjà existantes."
