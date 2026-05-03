# Wadjabati Version25 — Guide 2 PC

Cette version est corrigée pour Traefik en 2 PC. Traefik n'utilise pas le provider Docker automatique. Il utilise un fichier dynamique généré avec les IP des deux PC.

## Architecture conseillée

```text
PC1 = machine principale
- Traefik
- Consul
- RabbitMQ
- Redis
- PostgreSQL auth/user/assignment/notification
- web-service
- auth-service
- user-service
- assignment-service
- notification-service
- notification-worker

PC2 = machine calcul / services lourds
- PostgreSQL submission
- submission-service
- cv-service
- cv-identity-worker
```

## 1. Trouver les IP

Sur PC1 Windows :

```powershell
ipconfig
```

Sur PC2 Windows :

```powershell
ipconfig
```

Sur PC2 Fedora :

```bash
ip addr
```

Exemple :

```text
PC1_IP=192.168.1.20
PC2_IP=192.168.1.30
```

## 2. Ouvrir les ports

Sur PC1 :

```text
80, 8080, 8000, 8001, 8002, 8003, 8005, 5672, 15672, 8500, 6379
```

Sur PC2 :

```text
8004, 8006
```

Scripts disponibles :

```text
ops/twopc/scripts/open-firewall-pc1-windows.ps1
ops/twopc/scripts/open-firewall-pc2-windows.ps1
ops/twopc/scripts/open-firewall-pc2-fedora.sh
```

## 3. Préparer la configuration PC1

Depuis PC1 :

```powershell
cd C:\Users\...\Downloads\Wadjabati_Version25\Wadjabati_Version25\ops\twopc
Copy-Item .env.twopc.example .env.twopc
notepad .env.twopc
```

Renseigner les IP et les emails :

```env
PC1_IP=192.168.1.20
PC2_IP=192.168.1.30
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=votre_email@gmail.com
EMAIL_HOST_PASSWORD=mot_de_passe_application_gmail
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=Wadjabati <votre_email@gmail.com>
```

Générer le fichier Traefik dynamique :

```powershell
.\generate-traefik-dynamic.ps1
```

Cela crée :

```text
ops/twopc/traefik/dynamic/dynamic-services.yml
```

Ce fichier contient :

```text
submission-service -> http://PC2_IP:8004
cv-service         -> http://PC2_IP:8006
```

## 4. Copier le modèle sur PC2

Sur PC2, copier :

```text
cv-service/cv/ml_models/facenet_finetuned.pth
```

## 5. Lancer PC1

Depuis la racine du projet sur PC1 :

```powershell
docker compose -f ops/twopc/docker-compose.pc1.yml up -d --build
```

Vérifier :

```powershell
docker compose -f ops/twopc/docker-compose.pc1.yml ps
```

## 6. Lancer PC2

Sur PC2, créer aussi `.env.twopc` avec au minimum :

```env
PC1_IP=192.168.1.20
PC2_IP=192.168.1.30
INTERNAL_SECRET=wadjabati-internal-dev-secret
```

Puis lancer depuis la racine du projet sur PC2 :

```powershell
docker compose --env-file ops/twopc/.env.twopc -f ops/twopc/docker-compose.pc2.yml up -d --build
```

Sur Fedora :

```bash
docker compose --env-file ops/twopc/.env.twopc -f ops/twopc/docker-compose.pc2.yml up -d --build
```

## 7. Vérifier la communication réseau

Depuis PC1 :

```powershell
curl.exe http://192.168.1.30:8004/health/
curl.exe http://192.168.1.30:8006/health/
curl.exe http://192.168.1.30:8006/api/cv/model-status/
```

Depuis PC2 :

```bash
curl http://192.168.1.20:8001/health/
curl http://192.168.1.20:8002/health/
curl http://192.168.1.20:8005/health/
curl http://192.168.1.20:15672
```

## 8. Vérifier Traefik sur PC1

```powershell
curl.exe http://localhost/
curl.exe http://localhost/api/cv/health/
curl.exe http://localhost/api/submissions/health/
```

Regarder les logs :

```powershell
docker compose -f ops/twopc/docker-compose.pc1.yml logs --tail=100 traefik
```

Tu ne dois plus voir :

```text
providerName=docker
Failed to retrieve information of the docker client
```

## 9. Flux register étudiant en 2 PC

```text
Navigateur → PC1 web-service
PC1 web-service → PC1 auth-service : compte inactif
PC1 web-service → PC1 RabbitMQ : tâche identité
PC2 cv-identity-worker → PC1 RabbitMQ : consomme la tâche
PC2 cv-identity-worker → PC2 cv-service : OCR + FaceNet
PC2 cv-identity-worker → PC1 user-service : comparaison avec university_students
PC1 user-service → PC1 notification-service : demande email
PC1 notification-worker → Gmail SMTP : email résultat
```

## 10. Flux nouveau devoir en 2 PC

```text
Enseignant → PC1 web-service
PC1 web-service → PC1 assignment-service
PC1 assignment-service → PC1 notification-service
PC1 notification-worker → PC1 user-service : étudiants concernés
PC1 notification-worker → Gmail SMTP : emails étudiants
```

## 11. Arrêt

PC1 :

```powershell
docker compose -f ops/twopc/docker-compose.pc1.yml down
```

PC2 :

```powershell
docker compose -f ops/twopc/docker-compose.pc2.yml down
```

Éviter `-v` sauf reset complet.
