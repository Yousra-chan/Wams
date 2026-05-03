import os
import hmac
import hashlib
import time
import json
import base64

from django.contrib.auth import get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from .serializers import RegisterSerializer, UserSerializer

User = get_user_model()
INTERNAL_SECRET = os.getenv('INTERNAL_SECRET', 'wadjabati-internal-2024')

# ─────────────────────────────────────────────────────────────
# WS Token — token temporaire signé HMAC pour le WebSocket
# pendant la vérification d'identité (étudiant encore inactif)
# ─────────────────────────────────────────────────────────────
WS_TOKEN_TTL    = 600   # 10 minutes
WS_TOKEN_SECRET = os.getenv('WS_TOKEN_SECRET', 'wadjabati-ws-secret-2024')


def _generate_ws_token(user_id: int) -> str:
    """
    Génère un token signé HMAC-SHA256 encodé en base64.
    Format payload : {"user_id": <id>, "exp": <timestamp>}
    """
    payload = json.dumps({
        'user_id': user_id,
        'exp':     int(time.time()) + WS_TOKEN_TTL,
    }).encode()

    sig = hmac.new(
        WS_TOKEN_SECRET.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()

    token_data = json.dumps({
        'payload': payload.decode(),
        'sig':     sig,
    }).encode()

    return base64.urlsafe_b64encode(token_data).decode()


def verify_ws_token(token: str) -> int | None:
    """
    Vérifie et décode un ws_token.
    Retourne user_id si valide, None sinon.
    Appelé depuis notification-service/middleware.py.
    """
    try:
        token_data = json.loads(base64.urlsafe_b64decode(token.encode()))
        payload    = token_data['payload'].encode()
        sig        = token_data['sig']

        # Vérifier la signature
        expected_sig = hmac.new(
            WS_TOKEN_SECRET.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(sig, expected_sig):
            return None

        # Vérifier l'expiration
        data = json.loads(payload)
        if time.time() > data['exp']:
            return None

        return data['user_id']

    except Exception:
        return None


# ─────────────────────────────────────────────────────────────
# Views
# ─────────────────────────────────────────────────────────────

class RegisterView(APIView):
    """
    POST /api/auth/register/
    Creates a new user account.
    Students are inactive until scan verification passes.
    Teachers are active immediately.

    Returns:
      - JWT tokens (access + refresh) pour le web-service
      - ws_token : token temporaire HMAC signé (TTL 10 min)
        → utilisé par le frontend pour se connecter au WebSocket
          AVANT que le compte soit activé (is_active=False)
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            first_error = next(iter(serializer.errors.values()))[0]
            return Response(
                {
                    'error': str(first_error),
                    'details': serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        user    = serializer.save()
        refresh = RefreshToken.for_user(user)

        # Générer le ws_token uniquement pour les étudiants
        # (les teachers sont actifs immédiatement, pas besoin d'attendre)
        ws_token = _generate_ws_token(user.id) if user.role == 'student' else None

        return Response({
            'user_id':   user.id,
            'username':  user.username,
            'email':     user.email,
            'role':      user.role,
            'access':    str(refresh.access_token),
            'refresh':   str(refresh),
            'is_active': user.is_active,
            'ws_token':  ws_token,        # ← NOUVEAU : pour WS pendant vérif
            'message': (
                'Account created. Scan verification required.'
                if user.role == 'student'
                else 'Account created successfully.'
            ),
        }, status=status.HTTP_201_CREATED)


class WsTokenValidateView(APIView):
    """
    GET /api/auth/ws-token/validate/?token=<ws_token>
    Endpoint interne appelé par notification-service/middleware.py
    pour valider un ws_token sans avoir à partager le secret.

    Protégé par X-Internal-Key.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        if request.headers.get('X-Internal-Key', '') != INTERNAL_SECRET:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

        token = request.query_params.get('token', '')
        if not token:
            return Response({'valid': False, 'error': 'token manquant'}, status=400)

        user_id = verify_ws_token(token)
        if user_id is None:
            return Response({'valid': False}, status=status.HTTP_401_UNAUTHORIZED)

        # Retourner les infos minimales dont le middleware a besoin
        try:
            user = User.objects.get(id=user_id)
            return Response({
                'valid':    True,
                'user_id':  user.id,
                'id':       user.id,
                'username': user.username,
                'email':    user.email,
                'role':     user.role,
            })
        except User.DoesNotExist:
            return Response({'valid': False}, status=status.HTTP_401_UNAUTHORIZED)


class LoginView(APIView):
    """
    POST /api/auth/login/
    Authenticates user and returns JWT tokens.
    Blocks inactive students with a 403.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get('username', '').strip()
        password = request.data.get('password', '').strip()

        if not username or not password:
            return Response(
                {'error': 'Username and password required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            return Response(
                {'error': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        if not user.check_password(password):
            return Response(
                {'error': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        if not user.is_active:
            return Response(
                {'error': 'Account not activated. Identity verification pending.'},
                status=status.HTTP_403_FORBIDDEN
            )

        refresh = RefreshToken.for_user(user)
        return Response({
            'user_id':  user.id,
            'username': user.username,
            'email':    user.email,
            'role':     user.role,
            'access':   str(refresh.access_token),
            'refresh':  str(refresh),
        })


class LogoutView(APIView):
    """POST /api/auth/logout/ — Blacklists the refresh token."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'error': 'Refresh token required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'message': 'Logged out successfully'})
        except TokenError:
            return Response({'message': 'Logged out successfully'})


class ProfileView(APIView):
    """GET /api/auth/profile/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            'user_id':         request.user.id,
            'user_service_id': request.user.id,
            'id':              request.user.id,
            'username':        request.user.username,
            'email':           request.user.email,
            'role':            request.user.role,
            'is_active':       request.user.is_active,
        })


class ValidateTokenView(APIView):
    """
    GET /api/auth/validate/
    Called by all other services to validate a Bearer token.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            'valid':           True,
            'user_id':         request.user.id,
            'user_service_id': request.user.id,
            'id':              request.user.id,
            'username':        request.user.username,
            'email':           request.user.email,
            'role':            request.user.role,
            'is_active':       request.user.is_active,
        })


class CheckAvailabilityView(APIView):
    """
    GET /api/auth/check-availability/?username=...&email=...
    Internal/public-safe availability check used before pending student registration.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        # Accept both internal and frontend calls. It returns no sensitive data.
        username = str(request.query_params.get('username', '')).strip()
        email    = str(request.query_params.get('email', '')).strip().lower()

        if not username or not email:
            return Response(
                {'available': False, 'error': 'username et email requis'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(username__iexact=username).exists():
            return Response({
                'available': False,
                'field': 'username',
                'error': "Ce nom d'utilisateur existe déjà.",
            })

        if User.objects.filter(email__iexact=email).exists():
            return Response({
                'available': False,
                'field': 'email',
                'error': 'Cette adresse email est déjà utilisée.',
            })

        return Response({'available': True})


class CreateVerifiedStudentView(APIView):
    """
    POST /api/auth/users/create-verified-student/

    Internal endpoint called only by user-service after identity confirmation.
    It creates the final active auth account for a student. The password is
    passed as a Django password hash; the raw password is never stored in
    user-service and is not sent after verification.
    """
    permission_classes = []

    def post(self, request):
        if request.headers.get('X-Internal-Key', '') != INTERNAL_SECRET:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

        username      = str(request.data.get('username', '')).strip()
        email         = str(request.data.get('email', '')).strip().lower()
        password_hash = str(request.data.get('password_hash', '')).strip()

        if not username or not email or not password_hash:
            return Response(
                {'error': 'username, email et password_hash requis'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(username__iexact=username).exists():
            return Response(
                {'error': "Ce nom d'utilisateur existe déjà."},
                status=status.HTTP_409_CONFLICT,
            )

        if User.objects.filter(email__iexact=email).exists():
            return Response(
                {'error': 'Cette adresse email est déjà utilisée.'},
                status=status.HTTP_409_CONFLICT,
            )

        user = User(
            username=username,
            email=email,
            role='student',
            is_active=True,
        )
        user.password = password_hash
        user.save()

        return Response({
            'user_id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role,
            'is_active': user.is_active,
            'message': 'Verified student account created.',
        }, status=status.HTTP_201_CREATED)


class ActivateUserView(APIView):
    """
    PATCH /api/auth/users/<user_id>/activate/
    Called internally by user-service after scan verification passes.
    """
    permission_classes = []

    def patch(self, request, user_id):
        if request.headers.get('X-Internal-Key', '') != INTERNAL_SECRET:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

        try:
            user           = User.objects.get(id=user_id)
            user.is_active = bool(request.data.get('is_active', False))
            user.save(update_fields=['is_active'])
            return Response({
                'user_id':   user.id,
                'username':  user.username,
                'is_active': user.is_active,
            })
        except User.DoesNotExist:
            return Response(
                {'error': f'User {user_id} not found'},
                status=status.HTTP_404_NOT_FOUND
            )


class DeleteUserView(APIView):
    """
    GET    /api/auth/users/<user_id>/    — internal lookup for notifications.
    DELETE /api/auth/users/<user_id>/    — rollback zombie inactive student accounts.
    """
    permission_classes = []

    def get(self, request, user_id):
        if request.headers.get('X-Internal-Key', '') != INTERNAL_SECRET:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

        try:
            user = User.objects.get(id=user_id)
            return Response({
                'user_id': user.id,
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': user.role,
                'is_active': user.is_active,
            })
        except User.DoesNotExist:
            return Response({'error': f'User {user_id} not found'}, status=status.HTTP_404_NOT_FOUND)

    def delete(self, request, user_id):
        if request.headers.get('X-Internal-Key', '') != INTERNAL_SECRET:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

        try:
            user = User.objects.get(id=user_id)

            if user.is_active or user.role != 'student':
                return Response(
                    {'error': 'Cannot delete active or non-student accounts via this endpoint.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            username = user.username
            user.delete()
            return Response({
                'deleted':  True,
                'user_id':  user_id,
                'username': username,
            })

        except User.DoesNotExist:
            return Response({'deleted': True, 'user_id': user_id})