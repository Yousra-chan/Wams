# Modèle FaceNet fine-tuné

Le fichier réel du modèle entraîné doit être placé dans ce dossier avec ce nom exact :

```text
facenet_finetuned.pth
```

Ce fichier n'est pas généré par Docker. Il doit être exporté depuis le notebook exécuté sur Kaggle ou Google Colab.

Chemin attendu par Docker :

```text
cv-service/cv/ml_models/facenet_finetuned.pth
```

Le dossier `ml_models` est monté dans le conteneur avec Docker Compose. Donc, après avoir copié le fichier `.pth`, il suffit de redémarrer `cv-service` :

```bash
docker compose up -d cv-service
```

Vérification :

```bash
curl http://localhost:8006/api/cv/model-status/
```
