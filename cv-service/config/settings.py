import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR   = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv('SECRET_KEY', 'cv-service-secret-2024')
DEBUG      = True
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'cv',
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
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.debug',
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]

# SQLite suffit — cv-service ne stocke pas de données utilisateurs
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME':   BASE_DIR / 'db.sqlite3',
    }
}

REST_FRAMEWORK = {
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
}

CORS_ALLOW_ALL_ORIGINS = True
LANGUAGE_CODE = 'fr-fr'
TIME_ZONE     = 'Africa/Algiers'
USE_TZ        = True
STATIC_URL    = '/static/'
MEDIA_URL     = '/media/'
MEDIA_ROOT    = os.path.join(BASE_DIR, 'media')
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Deep Learning model configuration
# The real trained model is not generated inside Docker.
# Train it on Kaggle/Colab, then copy it to cv-service/cv/ml_models/facenet_finetuned.pth.
FACENET_MODEL_PATH = os.getenv(
    'FACENET_MODEL_PATH',
    os.path.join(BASE_DIR, 'cv', 'ml_models', 'facenet_finetuned.pth')
)

# Keep startup light: Docker health checks should not load PyTorch/EasyOCR.
CV_PRELOAD_MODELS = os.getenv('CV_PRELOAD_MODELS', 'false').lower() in ('1', 'true', 'yes', 'on')

# False by default: do not silently download FaceNet weights at runtime.
# Set to true only if you want to use the public VGGFace2 fallback instead of your fine-tuned .pth.
FACENET_ALLOW_PRETRAINED_FALLBACK = os.getenv(
    'FACENET_ALLOW_PRETRAINED_FALLBACK', 'false'
).lower() in ('1', 'true', 'yes', 'on')

# ── Microservices URLs ─────────────────────────────────────────────

AUTH_SERVICE_URL         = os.getenv('AUTH_SERVICE_URL', 'http://localhost:8001')
USER_SERVICE_URL         = os.getenv('USER_SERVICE_URL', 'http://localhost:8002')
INTERNAL_SECRET          = os.getenv('INTERNAL_SECRET', 'wadjabati-internal-2024')
ASSIGNMENT_SERVICE_URL   = os.getenv('ASSIGNMENT_SERVICE_URL', 'http://localhost:8003')
SUBMISSION_SERVICE_URL   = os.getenv('SUBMISSION_SERVICE_URL', 'http://localhost:8004')
NOTIFICATION_SERVICE_URL = os.getenv('NOTIFICATION_SERVICE_URL', 'http://localhost:8005')

# RabbitMQ configuration used by the CV service and its identity worker
RABBITMQ_HOST = os.getenv('RABBITMQ_HOST', 'localhost')
RABBITMQ_PORT = int(os.getenv('RABBITMQ_PORT', '5672'))
RABBITMQ_USER = os.getenv('RABBITMQ_USER', 'guest')
RABBITMQ_PASS = os.getenv('RABBITMQ_PASS', 'guest')
