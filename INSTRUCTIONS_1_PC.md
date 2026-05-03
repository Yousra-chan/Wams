# Wadjabati Version25 — Guide 1 PC

Cette version corrige Traefik : Traefik n'utilise plus le provider Docker automatique et ne monte plus `/var/run/docker.sock`. Il route avec le fichier :

```text
traefik/dynamic/dynamic-services.yml
```

## 1. Pré-requis

- Docker Desktop démarré.
- 8 Go RAM minimum, 12 Go recommandé.
- Le modèle `facenet_finetuned.pth`.

## 2. Préparer le dossier

```powershell
cd C:\Users\...\Downloads\Wadjabati_Version25\Wadjabati_Version25
```

Copier le modèle :

```powershell
Copy-Item "C:\chemin\vers\facenet_finetuned.pth" ".\cv-service\cv\ml_models\facenet_finetuned.pth" -Force
```

## 3. Configurer les emails

```powershell
Copy-Item .env.example .env
notepad .env
```

Renseigner :

```env
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=votre_email@gmail.com
EMAIL_HOST_PASSWORD=mot_de_passe_application_gmail
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=Wadjabati <votre_email@gmail.com>
```

## 4. Démarrer

```powershell
docker compose up -d --build
```

Ou lancement progressif :

```powershell
.\ops\onepc\start_one_pc.ps1
```

## 5. Vérifier

```powershell
docker compose ps
.\ops\onepc\health_check_one_pc.ps1
```

Tester le modèle :

```powershell
Invoke-WebRequest -UseBasicParsing http://localhost:8006/api/cv/model-status/
```

Il faut voir :

```text
model_present":true
```

## 6. Vérifier Traefik

Traefik doit fonctionner sans erreur `providerName=docker`.

```powershell
docker compose logs --tail=100 traefik
```

Tester :

```powershell
Invoke-WebRequest -UseBasicParsing http://localhost/
Invoke-WebRequest -UseBasicParsing http://localhost:8080
```

## 7. Créer les tables / migrations

Après un reset avec `down -v` :

```powershell
$services = @("auth-service","user-service","assignment-service","submission-service","notification-service","cv-service","web-service")
foreach ($s in $services) {
  docker compose exec $s python manage.py migrate --noinput
}
```

## 8. Créer l'étudiant officiel UniversityStudent

```powershell
.\scripts\seed_demo_university_student.ps1
```

Cela crée uniquement l'étudiant officiel dans `university_students`, pas de `StudentProfile`.

## 9. Tester register étudiant

Ouvrir :

```text
http://localhost:8000/register/
```

Flux attendu :

```text
register étudiant → compte inactif → RabbitMQ → cv-identity-worker → cv-service → user-service → email résultat
```

Suivre :

```powershell
docker compose logs -f cv-identity-worker
docker compose logs -f notification-worker
```

## 10. Tester devoir enseignant

Quand un enseignant publie un devoir :

```text
assignment-service → notification-service → notification-worker → emails étudiants concernés
```

Suivre :

```powershell
docker compose logs -f assignment-service
docker compose logs -f notification-worker
```

## 11. Interfaces utiles

```text
Application directe : http://localhost:8000
Traefik gateway     : http://localhost
Traefik dashboard   : http://localhost:8080
Consul              : http://localhost:8500
RabbitMQ            : http://localhost:15672  guest / guest
```

## 12. Arrêt

Garder les données :

```powershell
docker compose down
```

Supprimer toutes les bases :

```powershell
docker compose down -v
```
