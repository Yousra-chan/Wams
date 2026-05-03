# Instructions Docker - projet Wadjabati

Ce fichier contient les commandes principales pour lancer, tester et arrêter l'architecture microservices du projet Wadjabati avec Docker.

## 1. Prérequis

- Docker Desktop ou Docker Engine installé.
- Docker Compose v2 disponible avec la commande `docker compose`.
- Ports libres sur la machine : `80`, `8080`, `8500`, `15672`, `5672`, `6379`, `8000` à `8006`.

## 2. Lancer tout le projet

Depuis la racine du projet :

```bash
cd Wadjabati

docker compose build

docker compose up -d
```

La première construction peut être longue, surtout pour `cv-service`, car il installe les bibliothèques liées à l'OCR, OpenCV et PyTorch.

## 3. Vérifier que les conteneurs tournent

```bash
docker compose ps
```

Tous les services principaux doivent être en état `running` ou `healthy` :

- `auth-service`
- `user-service`
- `assignment-service`
- `submission-service`
- `notification-service`
- `web-service`
- `cv-service`
- `rabbitmq`
- `redis`
- `consul`
- `traefik`
- `notification-worker`
- `cv-identity-worker`

## 4. Accès aux interfaces

| Élément | URL |
|---|---|
| Application web via Traefik | http://localhost |
| Application web en accès direct | http://localhost:8000 |
| Dashboard Traefik | http://localhost:8080 |
| Interface RabbitMQ | http://localhost:15672 |
| Interface Consul | http://localhost:8500 |

Identifiants RabbitMQ par défaut :

```text
Utilisateur : guest
Mot de passe : guest
```

## 5. Accès direct aux microservices

| Service | URL directe | URL via Traefik |
|---|---|---|
| Auth Service | http://localhost:8001 | http://localhost/api/auth/ |
| User Service | http://localhost:8002 | http://localhost/api/users/ |
| Assignment Service | http://localhost:8003 | http://localhost/api/assignments/ |
| Submission Service | http://localhost:8004 | http://localhost/api/submissions/ |
| Notification Service | http://localhost:8005 | http://localhost/api/notifications/ |
| CV Service | http://localhost:8006 | http://localhost/api/cv/ |

## 6. Tests rapides de santé

```bash
curl http://localhost/health/
curl http://localhost:8001/health/
curl http://localhost:8002/health/
curl http://localhost:8003/health/
curl http://localhost:8004/health/
curl http://localhost:8005/health/
curl http://localhost:8006/health/
```

Vérifier les services enregistrés dans Consul :

```bash
curl http://localhost:8500/v1/catalog/services
```

## 7. Tester le routage Traefik

```bash
curl http://localhost/api/auth/validate/
curl http://localhost/api/users/departments/
curl http://localhost/api/cv/health/
```

Certaines routes protégées peuvent répondre `401` ou `403` si aucun token n'est fourni. C'est normal : cela prouve que le service répond derrière le reverse proxy.

## 8. Tester RabbitMQ et le flux asynchrone

Le flux asynchrone principal est la vérification d'identité :

1. L'utilisateur crée un compte étudiant dans l'interface web.
2. `web-service` publie un message dans la file RabbitMQ `identity_verification_queue`.
3. `cv-identity-worker` consomme ce message.
4. Le worker appelle `user-service` pour finaliser la vérification du profil étudiant.
5. Les notifications peuvent ensuite être envoyées par `notification-service`.

Suivre les logs du worker :

```bash
docker compose logs -f cv-identity-worker
```

Suivre les logs des notifications :

```bash
docker compose logs -f notification-service notification-worker
```

Voir la file dans RabbitMQ :

1. Ouvrir http://localhost:15672.
2. Se connecter avec `guest / guest`.
3. Aller dans l'onglet `Queues`.
4. Vérifier la file `identity_verification_queue`.

## 9. Créer un superutilisateur Django si nécessaire

Exemples :

```bash
docker compose exec auth-service python manage.py createsuperuser

docker compose exec user-service python manage.py createsuperuser

docker compose exec assignment-service python manage.py createsuperuser
```

## 10. Arrêter le projet

```bash
docker compose down
```

Pour arrêter et supprimer aussi les volumes de bases de données :

```bash
docker compose down -v
```

## 11. Redémarrer proprement

```bash
docker compose down

docker compose up -d
```

## 12. Points importants pour la démonstration

- Traefik est le point d'entrée frontal.
- Consul montre l'enregistrement des microservices.
- RabbitMQ montre la communication asynchrone.
- Chaque microservice a son propre conteneur et, pour les services métier principaux, sa propre base PostgreSQL.
- Les URLs internes Docker utilisent les noms des services, par exemple `http://auth-service:8000`.
