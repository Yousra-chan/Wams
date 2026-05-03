
import os
from celery import Celery

# Pointe vers le fichier settings Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# ✅ Le nom DOIT correspondre au nom du dossier de configuration
app = Celery("config")

# Charge toutes les variables préfixées CELERY_* depuis settings.py
app.config_from_object("django.conf:settings", namespace="CELERY")

# Découvre automatiquement les fichiers tasks.py dans chaque app de INSTALLED_APPS
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Tâche de diagnostic — utile pour vérifier que le worker fonctionne."""
    print(f"[debug_task] Request: {self.request!r}")