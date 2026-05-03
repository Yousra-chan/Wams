# config/__init__.py
#
# ⚠️  FICHIER CRITIQUE — ne pas laisser vide !
#
# Ce fichier force Django à charger l'application Celery AU DÉMARRAGE du serveur.
# Sans cet import, @shared_task n'est jamais enregistré et le Worker
# ne voit aucune tâche à consommer depuis RabbitMQ.

from .celery import app as celery_app

__all__ = ("celery_app",)