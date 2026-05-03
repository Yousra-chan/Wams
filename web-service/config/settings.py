import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR   = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv('SECRET_KEY')   # No fallback — must be set in env
DEBUG      = os.getenv('DEBUG', 'False') == 'True'

if not SECRET_KEY:
    raise ValueError("SECRET_KEY environment variable is not set.")

ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', '*').split(',')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'web',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'web.middleware.AuthMiddleware',  # Session-based auth guard
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [os.path.join(BASE_DIR, 'templates')],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.debug',
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME':   BASE_DIR / 'db.sqlite3',
    }
}

# ── CORS ──────────────────────────────────────────────────────────────────────
# In production, set CORS_ALLOWED_ORIGINS in your environment and remove
# CORS_ALLOW_ALL_ORIGINS, e.g.:
#   CORS_ALLOWED_ORIGINS = os.getenv('CORS_ALLOWED_ORIGINS', '').split(',')
CORS_ALLOW_ALL_ORIGINS = DEBUG  # Only open in dev; False in production (DEBUG=False)

# ── SESSION ───────────────────────────────────────────────────────────────────
SESSION_ENGINE          = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE      = 86400        # 24 hours
SESSION_COOKIE_HTTPONLY = True         # Prevent JS access to session cookie
SESSION_COOKIE_SECURE   = not DEBUG    # HTTPS only in production
SESSION_COOKIE_SAMESITE = 'Lax'

# ── MICROSERVICE URLS ─────────────────────────────────────────────────────────
AUTH_SERVICE_URL         = os.getenv('AUTH_SERVICE_URL',         'http://localhost:8001')
USER_SERVICE_URL         = os.getenv('USER_SERVICE_URL',         'http://localhost:8002')
ASSIGNMENT_SERVICE_URL   = os.getenv('ASSIGNMENT_SERVICE_URL',   'http://localhost:8003')
SUBMISSION_SERVICE_URL   = os.getenv('SUBMISSION_SERVICE_URL',   'http://localhost:8004')
NOTIFICATION_SERVICE_URL = os.getenv('NOTIFICATION_SERVICE_URL', 'http://localhost:8005')
CV_SERVICE_URL           = os.getenv('CV_SERVICE_URL',           'http://localhost:8006')
INTERNAL_SECRET          = os.getenv('INTERNAL_SECRET')          # No fallback

# RabbitMQ used by the UI to publish identity verification events
RABBITMQ_HOST = os.getenv('RABBITMQ_HOST', 'localhost')
RABBITMQ_PORT = int(os.getenv('RABBITMQ_PORT', '5672'))
RABBITMQ_USER = os.getenv('RABBITMQ_USER', 'guest')
RABBITMQ_PASS = os.getenv('RABBITMQ_PASS', 'guest')
NOTIF_WS_HOST = os.getenv('NOTIF_WS_HOST', '')

LANGUAGE_CODE = 'fr-fr'
TIME_ZONE     = 'Africa/Algiers'
USE_TZ        = True
STATIC_URL    = '/static/'
MEDIA_URL     = '/media/'
MEDIA_ROOT    = os.path.join(BASE_DIR, 'media')
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'