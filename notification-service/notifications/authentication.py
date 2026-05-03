import requests
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class RemoteUser:
    def __init__(self, data):
        self.id               = data.get('id')
        self.username         = data.get('username')
        self.email            = data.get('email')
        self.role             = data.get('role')
        self.is_authenticated = True

    @property
    def is_teacher(self):
        return self.role == 'teacher'

    @property
    def is_student(self):
        return self.role == 'student'


class RemoteJWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return None
        token = auth_header.split(' ')[1]
        try:
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/profile/",
                headers={'Authorization': f'Bearer {token}'},
                timeout=5
            )
            if response.status_code == 200:
                return (RemoteUser(response.json()), token)
            raise AuthenticationFailed('Token invalide')
        except requests.exceptions.ConnectionError:
            raise AuthenticationFailed('auth-service non disponible')
        except requests.exceptions.Timeout:
            raise AuthenticationFailed('auth-service timeout')