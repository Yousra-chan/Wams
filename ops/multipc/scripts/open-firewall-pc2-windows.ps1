# Exécuter PowerShell en administrateur sur PC2 Windows.
New-NetFirewallRule -DisplayName "Wadjabati PC2 Business" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8001,8002,8003 -ErrorAction SilentlyContinue
Write-Host "Règles pare-feu PC2 ajoutées ou déjà existantes."
