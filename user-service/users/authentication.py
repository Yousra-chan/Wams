import requests
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class RemoteUser:
    """
    Represents a user coming from auth-service
    + linked user-service identity (IMPORTANT for your architecture)
    """

    def __init__(self, data):
        # ─────────────────────────────
        # Identity mapping (CRITICAL FIX)
        # ─────────────────────────────

        self.id = data.get('user_id') or data.get('id')  # auth-service ID

        # IMPORTANT: link to user-service profile
        self.user_service_id = data.get('user_service_id')

        self.username = data.get('username')
        self.email = data.get('email')
        self.role = data.get('role')

        self.is_authenticated = True

    # ─────────────────────────────
    # ROLE HELPERS
    # ─────────────────────────────

    @property
    def is_student(self):
        return self.role == 'student'

    @property
    def is_teacher(self):
        return self.role == 'teacher'

    @property
    def is_admin(self):
        return self.role == 'admin'


class RemoteJWTAuthentication(BaseAuthentication):
    """
    Flow:
    1. Extract JWT from request
    2. Validate with auth-service
    3. Return RemoteUser
    """

    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')

        if not auth_header.startswith('Bearer '):
            return None  # anonymous

        token = auth_header.split(' ')[1]

        try:
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/validate/",
                headers={'Authorization': f'Bearer {token}'},
                timeout=5
            )

            if response.status_code != 200:
                raise AuthenticationFailed('Token invalide ou expiré')

            data = response.json()

            # ⚠️ IMPORTANT: ensure consistency
            if 'role' not in data:
                raise AuthenticationFailed('Payload auth-service incomplet')

            return (RemoteUser(data), token)

        except requests.exceptions.ConnectionError:
            raise AuthenticationFailed('auth-service non disponible')

        except requests.exceptions.Timeout:
            raise AuthenticationFailed('auth-service timeout')

        except AuthenticationFailed:
            raise

        except Exception as e:
            raise AuthenticationFailed(f'Erreur authentification: {str(e)}')