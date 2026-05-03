# Exécuter PowerShell en administrateur sur PC2 Windows.
New-NetFirewallRule -DisplayName "Wadjabati PC2 Two-PC" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8004,8006 -ErrorAction SilentlyContinue
Write-Host "Règles pare-feu PC2 ajoutées ou déjà existantes."
