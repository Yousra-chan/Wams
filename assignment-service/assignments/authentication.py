import requests
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

class RemoteUser:
    """
    Represents the connected user.
    Data is fetched from auth-service, but we map it to match our 
    architecture's expectations for ownership and roles.
    """
    def __init__(self, data):
        # The primary ID used for ownership (maps to teacher_id in Assignment model)
        # We check 'user_id' first to be consistent with your User Service logic
        self.id = data.get('user_id') or data.get('id')
        
        # Link to the profile ID in user-service (useful for filtering by dept/group)
        self.user_service_id = data.get('user_service_id')
        
        self.username = data.get('username')
        self.email    = data.get('email')
        self.role     = data.get('role')
        
        # Identity for Django's IsAuthenticated permission
        self.is_authenticated = True

    @property
    def is_teacher(self):
        return self.role == 'teacher'

    @property
    def is_student(self):
        return self.role == 'student'

    # Needed for some internal Django rest framework checks
    def __str__(self):
        return self.username


class RemoteJWTAuthentication(BaseAuthentication):
    """
    Validates the JWT by calling the Auth-Service.
    Returns a RemoteUser instance if valid.
    """
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')

        if not auth_header.startswith('Bearer '):
            return None

        token = auth_header.split(' ')[1]

        try:
            # We call /validate/ or /profile/ depending on your auth-service setup.
            # Your User-Service uses /validate/, ensure this matches!
            response = requests.get(
                f"{settings.AUTH_SERVICE_URL}/api/auth/validate/",
                headers={'Authorization': f'Bearer {token}'},
                timeout=5
            )

            if response.status_code != 200:
                raise AuthenticationFailed('Token invalide ou expiré')

            data = response.json()
            
            # Ensure we have the minimum data required to function
            if not data.get('role'):
                raise AuthenticationFailed('Payload auth-service incomplet (role manquant)')

            return (RemoteUser(data), token)

        except requests.exceptions.ConnectionError:
            raise AuthenticationFailed('auth-service non disponible')
        except requests.exceptions.Timeout:
            raise AuthenticationFailed('auth-service timeout')
        except Exception as e:
            raise AuthenticationFailed(f"Erreur d'authentification: {str(e)}")