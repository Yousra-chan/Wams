import requests
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class RemoteUser:
    """
    Lightweight user object built from auth-service /validate/ response.
    user_service_id = auth user ID (same value, mirrored by auth-service).
    """
    def __init__(self, data):
        # auth-service ID — used as student_id / teacher_id FK in all services
        self.id              = data.get('user_id') or data.get('id')
        # FIX: user_service_id is now returned by ValidateTokenView.
        # Fall back to self.id so we never end up with None even if the
        # auth-service is running an older version of the code.
        self.user_service_id = data.get('user_service_id') or self.id

        self.username         = data.get('username')
        self.email            = data.get('email')
        self.role             = data.get('role')
        self.is_active        = data.get('is_active', False)
        self.is_authenticated = True
        self.is_anonymous     = False

    @property
    def is_teacher(self):
        return self.role == 'teacher'

    @property
    def is_student(self):
        return self.role == 'student'

    def __str__(self):
        return f"{self.username} ({self.role})"


class RemoteJWTAuthentication(BaseAuthentication):
    """
    Validates Bearer tokens by calling auth-service /api/auth/validate/.

    FIX: was calling /api/auth/profile/ — switched to /api/auth/validate/
    because that endpoint is designed for inter-service token validation
    and now returns user_service_id.

    FIX: removed the hard block on missing user_service_id. Instead we
    fall back to the auth user ID so teachers (who have no StudentProfile)
    are never accidentally rejected.
    """

    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')

        if not auth_header.startswith('Bearer '):
            return None  # anonymous — let permission classes handle it

        token = auth_header.split(' ')[1]

        try:
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/validate/",
                headers={'Authorization': f'Bearer {token}'},
                timeout=5,
            )

            if response.status_code != 200:
                raise AuthenticationFailed('Session expirée ou token invalide.')

            data = response.json()

            if not data.get('role'):
                raise AuthenticationFailed('Payload auth-service incomplet : role manquant.')

            return (RemoteUser(data), token)

        except requests.exceptions.ConnectionError:
            raise AuthenticationFailed("Le service d'authentification est injoignable.")
        except requests.exceptions.Timeout:
            raise AuthenticationFailed("Délai d'attente dépassé pour l'authentification.")
        except AuthenticationFailed:
            raise
        except Exception as e:
            raise AuthenticationFailed(f"Erreur authentification : {e}")