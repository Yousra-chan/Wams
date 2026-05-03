from django.apps import AppConfig


class CvConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cv'

    def ready(self):
        """
        Optional model preloading.

        By default the CV models are NOT loaded at Django startup. This keeps
        /health/ fast and prevents the container from failing just because the
        fine-tuned .pth file has not been copied yet.

        To preload models at startup, set CV_PRELOAD_MODELS=true.
        """
        import os
        import sys

        managed_commands = {'migrate', 'makemigrations', 'shell', 'collectstatic', 'test', 'check'}
        if any(cmd in sys.argv for cmd in managed_commands):
            return

        if os.environ.get('RUN_MAIN') != 'true':
            return

        preload = os.environ.get('CV_PRELOAD_MODELS', 'false').lower() in ('1', 'true', 'yes', 'on')
        if not preload:
            print('CV model preload disabled. Models will be loaded on first inference request.')
            return

        from .face_engine import get_face_engine
        from .ocr_engine import get_ocr_engine
        try:
            get_face_engine()
            get_ocr_engine()
            print('✅ Modèles CV chargés au démarrage')
        except Exception as e:
            print(f'⚠️ Erreur chargement modèles CV : {e}')
